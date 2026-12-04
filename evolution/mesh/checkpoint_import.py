"""Import an attested mesh checkpoint and rehearse recovery on an in-memory staging node."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Mapping

from attestation_verifier import verify_attestation
from continuity import ContinuityError, MeshContinuity, VerifiedCheckpoint
from export_script import ExportScript


class CheckpointImportError(ValueError):
    """Raised when an attested checkpoint cannot be imported safely."""


def _git_show(repo_root: Path, commit: str, mesh_prefix: str, relative_path: str) -> bytes:
    parsed = PurePosixPath(relative_path)
    if parsed.is_absolute() or "\\" in relative_path or any(
        part in ("", ".", "..") for part in parsed.parts
    ):
        raise CheckpointImportError(f"unsafe checkpoint path: {relative_path}")
    git_path = f"{mesh_prefix}/{relative_path}"
    try:
        result = subprocess.run(
            ["git", "-C", str(repo_root), "show", f"{commit}:{git_path}"],
            check=True,
            capture_output=True,
            timeout=30,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise CheckpointImportError(f"unable to read source file from commit: {relative_path}") from exc
    return result.stdout


def run_sandbox_recovery_drill(
    engine: MeshContinuity,
    checkpoint: VerifiedCheckpoint,
    *,
    governance_key: str = "",
) -> dict[str, Any]:
    """Corrupt a disposable in-memory staging node, detect divergence, and restore it."""
    trusted_files = checkpoint.files.copy()
    candidates = [path for path in sorted(trusted_files) if path != "preamble.py"]
    if not candidates:
        raise CheckpointImportError("checkpoint needs at least one non-preamble source file for the drill")
    corrupt_path = candidates[0]
    divergent_files = trusted_files.copy()
    divergent_files[corrupt_path] += b"\n# controlled staging corruption probe\n"

    preamble = trusted_files.get("preamble.py")
    if preamble is None:
        raise CheckpointImportError("checkpoint does not contain preamble.py")
    preamble_hash = hashlib.sha256(preamble).hexdigest()

    with tempfile.TemporaryDirectory(prefix="mesh-staging-drill-") as directory:
        root = Path(directory)
        for relative_path, content in divergent_files.items():
            parsed = PurePosixPath(relative_path)
            target = root.joinpath(*parsed.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        divergent_export = ExportScript(
            root_dir=root,
            governance_key=governance_key,
            preamble_hash=preamble_hash,
        ).export(commit=checkpoint.commit)

    staging_node = {
        "files": divergent_files,
        "export_data": divergent_export,
    }
    before = engine.assess_node(
        "staging-node",
        staging_node["export_data"],
        staging_node["files"],
        checkpoint.checkpoint_id,
    )
    if before.get("status") != "divergent" or before.get("repair_allowed") is not True:
        raise CheckpointImportError(f"staging divergence was not detected: {before}")

    plan = engine.plan_recovery(
        "staging-node", checkpoint.checkpoint_id, staging_node["files"]
    )
    outcome = engine.apply_sandbox_recovery(
        plan,
        {"staging-node": staging_node},
        sandbox=True,
    )
    after = engine.assess_node(
        "staging-node",
        staging_node["export_data"],
        staging_node["files"],
        checkpoint.checkpoint_id,
    )
    if outcome.get("status") != "recovered" or after.get("status") != "in-sync":
        raise CheckpointImportError(
            f"staging recovery failed to converge: outcome={outcome}, assessment={after}"
        )
    if staging_node["files"] != trusted_files:
        raise CheckpointImportError("recovered staging contents differ from the trusted checkpoint")

    return {
        "node_id": "staging-node",
        "corrupted_path": corrupt_path,
        "before": before["status"],
        "recovery": outcome["status"],
        "after": after["status"],
        "files_changed": outcome["files_changed"],
        "sandbox_only": outcome["sandbox_only"],
        "plan_consumed": outcome["plan_consumed"],
        "merkle_root": after["observed_root"],
    }


def import_attested_checkpoint(
    export_path: str | Path,
    *,
    repository: str,
    repo_root: str | Path = ".",
    source_ref: str = "refs/heads/main",
    checkpoint_id: str | None = None,
    node_id: str = "attested-checkpoint-import",
    attestation_verifier: Callable[..., object] = verify_attestation,
) -> dict[str, Any]:
    """Verify provenance, load source bytes from the exact commit, register, and rehearse."""
    artifact = Path(export_path)
    if not artifact.is_file():
        raise CheckpointImportError(f"checkpoint export does not exist: {artifact}")
    try:
        export_data = json.loads(artifact.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckpointImportError("checkpoint export is not valid JSON") from exc
    if not isinstance(export_data, dict):
        raise CheckpointImportError("checkpoint export must be a JSON object")

    commit = export_data.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise CheckpointImportError("checkpoint does not contain a full commit SHA")
    manifest = MeshContinuity._validated_manifest(export_data)

    root = Path(repo_root).resolve()
    try:
        head = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout.strip()
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise CheckpointImportError("repo_root must be a Git checkout with the source commit") from exc
    if head != commit:
        raise CheckpointImportError(
            f"checkout HEAD {head} does not match checkpoint commit {commit}"
        )

    signer_workflow = (
        f"{repository}/.github/workflows/evolution-mesh-release.yml"
    )
    try:
        receipt = attestation_verifier(
            artifact,
            repository=repository,
            source_commit=commit,
            source_ref=source_ref,
            signer_workflow=signer_workflow,
        )
    except Exception as exc:
        raise CheckpointImportError(f"checkpoint provenance verification failed: {exc}") from exc

    files: dict[str, bytes] = {}
    for entry in manifest:
        path = entry["path"]
        files[path] = _git_show(root, commit, "evolution/mesh", path)

    governance_key = os.environ.get("CONTROL12_GOVERNANCE_KEY", "")
    engine = MeshContinuity(governance_key)
    try:
        checkpoint = engine.register_checkpoint(
            node_id,
            export_data,
            files,
            attestation=receipt,
            repository=repository,
            source_ref=source_ref,
            signer_workflow=signer_workflow,
            checkpoint_id=checkpoint_id or commit,
        )
    except ContinuityError as exc:
        raise CheckpointImportError(f"checkpoint import rejected: {exc}") from exc

    drill = run_sandbox_recovery_drill(
        engine,
        checkpoint,
        governance_key=governance_key,
    )
    return {
        "status": "imported-and-rehearsed",
        "checkpoint_id": checkpoint.checkpoint_id,
        "commit": checkpoint.commit,
        "merkle_root": checkpoint.merkle_root,
        "repository": repository,
        "source_ref": source_ref,
        "signer_workflow": signer_workflow,
        "file_count": len(checkpoint.files),
        "attestation_verified": True,
        "staging_drill": drill,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", required=True, help="path to mesh-export.json")
    parser.add_argument("--repo", required=True, help="GitHub repository in owner/name form")
    parser.add_argument("--repo-root", default=".", help="checkout at the exact artifact commit")
    parser.add_argument("--source-ref", default="refs/heads/main")
    parser.add_argument("--checkpoint-id", default=None)
    parser.add_argument("--node-id", default="attested-checkpoint-import")
    args = parser.parse_args(argv)

    try:
        result = import_attested_checkpoint(
            args.export,
            repository=args.repo,
            repo_root=args.repo_root,
            source_ref=args.source_ref,
            checkpoint_id=args.checkpoint_id,
            node_id=args.node_id,
        )
    except CheckpointImportError as exc:
        print(f"CHECKPOINT_IMPORT_FAILED: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
