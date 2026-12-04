"""Generation-2 checkpoint continuity, divergence detection, and sandbox recovery.

This module verifies the existing mesh-export/v1 format. Sigstore provenance is
verified by the caller (for example, with `gh attestation verify`); a
`provenance_verified=True` value must only be supplied after that independent
verification has succeeded. Recovery writes only to an explicitly supplied
in-memory sandbox mapping and never modifies a live filesystem or remote node.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Mapping

from attestation_verifier import VerifiedAttestation, is_verified_attestation
from export_script import ExportVerifier


class ContinuityError(ValueError):
    """Raised when a checkpoint or recovery operation fails closed."""


@dataclass(frozen=True)
class VerifiedCheckpoint:
    checkpoint_id: str
    node_id: str
    commit: str
    merkle_root: str
    export_data: dict[str, Any]
    files: dict[str, bytes]
    provenance_verified: bool


class MeshContinuity:
    """Compare node exports with trusted releases and rehearse safe recovery."""

    def __init__(self, governance_key: str = ""):
        self.governance_key = governance_key or ""
        self._checkpoints: dict[str, VerifiedCheckpoint] = {}
        self._recovery_plans: dict[str, dict[str, Any]] = {}
        self._consumed_plans: set[str] = set()

    @staticmethod
    def _as_bytes(value: str | bytes) -> bytes:
        if isinstance(value, bytes):
            return value
        if isinstance(value, str):
            return value.encode("utf-8")
        raise ContinuityError("file contents must be UTF-8 text or bytes")

    @classmethod
    def _files_digest(cls, files: Mapping[str, str | bytes]) -> str:
        digest = hashlib.sha256()
        for path in sorted(files):
            if not isinstance(path, str):
                raise ContinuityError("file paths must be strings")
            encoded_path = path.encode("utf-8")
            content_hash = hashlib.sha256(cls._as_bytes(files[path])).digest()
            digest.update(len(encoded_path).to_bytes(4, "big"))
            digest.update(encoded_path)
            digest.update(content_hash)
        return digest.hexdigest()

    @staticmethod
    def _validated_manifest(export_data: Mapping[str, Any]) -> list[dict[str, Any]]:
        if export_data.get("schema") != "control12.mesh-export/v1":
            raise ContinuityError("unsupported mesh export schema")
        manifest = export_data.get("manifest")
        if not isinstance(manifest, list) or not manifest:
            raise ContinuityError("checkpoint manifest is missing or empty")

        normalized: list[dict[str, Any]] = []
        seen: set[str] = set()
        for entry in manifest:
            if not isinstance(entry, dict):
                raise ContinuityError("manifest entry must be an object")
            path = entry.get("path")
            digest = entry.get("hash")
            size = entry.get("size")
            if not isinstance(path, str) or not path or "\\" in path:
                raise ContinuityError("manifest contains an unsafe path")
            parsed = PurePosixPath(path)
            if parsed.is_absolute() or any(part in ("", ".", "..") for part in parsed.parts):
                raise ContinuityError(f"manifest contains an unsafe path: {path}")
            if str(parsed) != path or path in seen:
                raise ContinuityError("manifest paths must be canonical and unique")
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ContinuityError(f"manifest hash is invalid: {path}")
            if isinstance(size, bool) or not isinstance(size, int) or size < 0:
                raise ContinuityError(f"manifest size is invalid: {path}")
            seen.add(path)
            normalized.append({"path": path, "hash": digest, "size": size})

        paths = [entry["path"] for entry in normalized]
        if paths != sorted(paths):
            raise ContinuityError("manifest paths must be sorted")
        if export_data.get("file_count") != len(normalized):
            raise ContinuityError("manifest file_count does not match")
        return normalized

    def _verify_export(
        self,
        export_data: Mapping[str, Any],
        file_contents: Mapping[str, str | bytes],
    ) -> tuple[str, dict[str, bytes]]:
        if not isinstance(export_data, Mapping) or not isinstance(file_contents, Mapping):
            raise ContinuityError("export and file contents must be mappings")
        manifest = self._validated_manifest(export_data)
        expected_paths = {entry["path"] for entry in manifest}
        if set(file_contents) != expected_paths:
            raise ContinuityError("supplied files do not exactly match the manifest")

        normalized_files = {
            path: self._as_bytes(content) for path, content in file_contents.items()
        }
        verifier = ExportVerifier(self.governance_key)
        try:
            valid, reason = verifier.verify(export_data, normalized_files)
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ContinuityError(f"malformed checkpoint: {exc}") from exc
        if not valid:
            raise ContinuityError(f"checkpoint verification failed: {reason}")

        root = export_data.get("merkle_root")
        if not isinstance(root, str) or not re.fullmatch(r"[0-9a-f]{64}", root):
            raise ContinuityError("checkpoint Merkle root is invalid")
        return root, normalized_files

    def register_checkpoint(
        self,
        node_id: str,
        export_data: Mapping[str, Any],
        file_contents: Mapping[str, str | bytes],
        *,
        attestation: VerifiedAttestation,
        repository: str,
        source_ref: str,
        signer_workflow: str,
        checkpoint_id: str | None = None,
    ) -> VerifiedCheckpoint:
        """Register only an export bound to a successful GitHub provenance verification."""
        if not isinstance(node_id, str) or not node_id.strip():
            raise ContinuityError("node_id is required")
        if not isinstance(export_data, Mapping):
            raise ContinuityError("export_data must be a mapping")
        artifact_bytes = (
            json.dumps(dict(export_data), indent=2, sort_keys=True) + "\\n"
        ).encode("utf-8")
        artifact_digest = hashlib.sha256(artifact_bytes).hexdigest()
        commit = export_data.get("commit")
        if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ContinuityError("checkpoint must be bound to a full Git commit SHA")
        if not is_verified_attestation(
            attestation,
            artifact_sha256=artifact_digest,
            repository=repository,
            source_commit=commit,
            source_ref=source_ref,
            signer_workflow=signer_workflow,
        ):
            raise ContinuityError(
                "checkpoint is not trusted: matching GitHub/Sigstore verification receipt required"
            )
        root, normalized_files = self._verify_export(export_data, file_contents)
        identity = checkpoint_id or commit
        if not isinstance(identity, str) or not identity.strip():
            raise ContinuityError("checkpoint_id is required")
        existing = self._checkpoints.get(identity)
        if existing:
            if existing.merkle_root != root or existing.commit != commit:
                raise ContinuityError("checkpoint_id is already bound to other content")
            return existing

        record = VerifiedCheckpoint(
            checkpoint_id=identity,
            node_id=node_id,
            commit=commit,
            merkle_root=root,
            export_data=copy.deepcopy(dict(export_data)),
            files=normalized_files.copy(),
            provenance_verified=True,
        )
        self._checkpoints[identity] = record
        return record

    def assess_node(
        self,
        node_id: str,
        export_data: Mapping[str, Any],
        file_contents: Mapping[str, str | bytes],
        expected_checkpoint_id: str,
    ) -> dict[str, Any]:
        """Classify a node as in sync, divergent, invalid, or lacking an anchor."""
        expected = self._checkpoints.get(expected_checkpoint_id)
        if expected is None:
            return {
                "node_id": node_id,
                "status": "unknown-anchor",
                "expected_checkpoint_id": expected_checkpoint_id,
                "repair_allowed": False,
            }
        try:
            local_root, _ = self._verify_export(export_data, file_contents)
        except ContinuityError as exc:
            return {
                "node_id": node_id,
                "status": "invalid-local-checkpoint",
                "expected_checkpoint_id": expected_checkpoint_id,
                "expected_root": expected.merkle_root,
                "reason": str(exc),
                "repair_allowed": True,
            }

        in_sync = hmac.compare_digest(local_root, expected.merkle_root)
        return {
            "node_id": node_id,
            "status": "in-sync" if in_sync else "divergent",
            "expected_checkpoint_id": expected_checkpoint_id,
            "expected_root": expected.merkle_root,
            "observed_root": local_root,
            "repair_allowed": not in_sync,
        }

    def compare_lineage(
        self, earlier_checkpoint_id: str, later_checkpoint_id: str
    ) -> dict[str, Any]:
        """Return a deterministic file-level difference between two trusted releases."""
        earlier = self._checkpoints.get(earlier_checkpoint_id)
        later = self._checkpoints.get(later_checkpoint_id)
        if earlier is None or later is None:
            raise ContinuityError("both lineage checkpoints must be trusted and registered")

        old_entries = {
            entry["path"]: entry for entry in earlier.export_data["manifest"]
        }
        new_entries = {
            entry["path"]: entry for entry in later.export_data["manifest"]
        }
        added = sorted(new_entries.keys() - old_entries.keys())
        removed = sorted(old_entries.keys() - new_entries.keys())
        modified = sorted(
            path for path in old_entries.keys() & new_entries.keys()
            if old_entries[path]["hash"] != new_entries[path]["hash"]
        )
        return {
            "earlier_checkpoint": earlier.checkpoint_id,
            "later_checkpoint": later.checkpoint_id,
            "earlier_commit": earlier.commit,
            "later_commit": later.commit,
            "earlier_root": earlier.merkle_root,
            "later_root": later.merkle_root,
            "root_changed": earlier.merkle_root != later.merkle_root,
            "added": added,
            "removed": removed,
            "modified": modified,
        }

    def plan_recovery(
        self,
        node_id: str,
        trusted_checkpoint_id: str,
        current_files: Mapping[str, str | bytes],
    ) -> dict[str, Any]:
        """Create a one-use recovery plan; this method does not modify node state."""
        source = self._checkpoints.get(trusted_checkpoint_id)
        if source is None or not source.provenance_verified:
            raise ContinuityError("recovery source is not a trusted checkpoint")
        if not isinstance(node_id, str) or not node_id.strip():
            raise ContinuityError("node_id is required")

        plan_id = secrets.token_hex(16)
        plan = {
            "plan_id": plan_id,
            "node_id": node_id,
            "source_checkpoint_id": source.checkpoint_id,
            "source_root": source.merkle_root,
            "expected_current_files_digest": self._files_digest(current_files),
            "replacement_paths": sorted(source.files),
            "mode": "sandbox-only",
            "one_time": True,
        }
        self._recovery_plans[plan_id] = {
            **plan,
            "source": source,
        }
        return plan

    def apply_sandbox_recovery(
        self,
        plan: Mapping[str, Any],
        sandbox_nodes: dict[str, dict[str, Any]],
        *,
        sandbox: bool = False,
    ) -> dict[str, Any]:
        """Apply a planned restore only to a caller-owned in-memory test node."""
        if sandbox is not True:
            raise ContinuityError("recovery refused: explicit sandbox=True is required")
        if not isinstance(plan, Mapping):
            raise ContinuityError("recovery plan must be a mapping")
        plan_id = plan.get("plan_id")
        if not isinstance(plan_id, str) or plan_id in self._consumed_plans:
            raise ContinuityError("recovery plan is invalid or has already been used")
        stored = self._recovery_plans.get(plan_id)
        if stored is None or dict(plan) != {
            key: value for key, value in stored.items() if key != "source"
        }:
            raise ContinuityError("recovery plan does not match the issued plan")

        node_id = stored["node_id"]
        state = sandbox_nodes.get(node_id)
        if not isinstance(state, dict) or not isinstance(state.get("files"), Mapping):
            raise ContinuityError("sandbox node state is missing or malformed")
        current_digest = self._files_digest(state["files"])
        if not hmac.compare_digest(
            current_digest, stored["expected_current_files_digest"]
        ):
            raise ContinuityError("sandbox node changed after planning; create a new plan")

        source: VerifiedCheckpoint = stored["source"]
        restored_files = source.files.copy()
        # Verify before changing state, so a failed verification leaves the sandbox intact.
        verified_root, _ = self._verify_export(source.export_data, restored_files)
        if not hmac.compare_digest(verified_root, stored["source_root"]):
            raise ContinuityError("trusted recovery source no longer matches its root")

        previous_files = state["files"]
        changed_paths = sorted(
            path for path in set(previous_files) | set(restored_files)
            if path not in previous_files
            or path not in restored_files
            or self._as_bytes(previous_files[path]) != restored_files[path]
        )
        state["files"] = restored_files
        state["export_data"] = copy.deepcopy(source.export_data)
        self._consumed_plans.add(plan_id)
        self._recovery_plans.pop(plan_id, None)

        return {
            "node_id": node_id,
            "status": "recovered",
            "checkpoint_id": source.checkpoint_id,
            "merkle_root": verified_root,
            "files_changed": changed_paths,
            "sandbox_only": True,
            "plan_consumed": True,
        }
