"""Generation 5: authenticated node heartbeats and approval-gated recovery intent.

This module is a deterministic control-plane reference implementation. It performs
no network I/O and never applies changes to a node or production environment.
Node and steward keys are injected by an operator; production deployments should
use per-node asymmetric signing keys and a managed secret store.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import time
from dataclasses import dataclass
from typing import Any, Mapping


class MeshIdentityError(ValueError):
    """Raised when node identity, liveness, or approval validation fails."""


def _canonical(value: Mapping[str, Any]) -> bytes:
    return json.dumps(dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def _mac(payload: Mapping[str, Any], key: str) -> str:
    if not isinstance(key, str) or len(key) < 32:
        raise MeshIdentityError("keys must contain at least 32 characters")
    return hmac.new(key.encode("utf-8"), _canonical(payload), hashlib.sha256).hexdigest()


@dataclass(frozen=True)
class NodeIdentity:
    node_id: str
    key: str
    enrolled_at: int
    enabled: bool = True


class NodeRegistry:
    """Explicit allowlist; enrollment is an operator action, not self-service."""

    def __init__(self) -> None:
        self._nodes: dict[str, NodeIdentity] = {}

    def enroll(self, node_id: str, key: str, *, approved: bool = False, now: int | None = None) -> NodeIdentity:
        if approved is not True:
            raise MeshIdentityError("operator-approval-required")
        if not isinstance(node_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{1,127}", node_id):
            raise MeshIdentityError("invalid-node-id")
        if not isinstance(key, str) or len(key) < 32:
            raise MeshIdentityError("node-key-too-short")
        if node_id in self._nodes:
            raise MeshIdentityError("node-already-enrolled")
        identity = NodeIdentity(node_id, key, int(time.time() if now is None else now))
        self._nodes[node_id] = identity
        return identity

    def disable(self, node_id: str) -> None:
        identity = self._nodes.get(node_id)
        if identity is None:
            raise MeshIdentityError("unknown-node")
        self._nodes[node_id] = NodeIdentity(identity.node_id, identity.key, identity.enrolled_at, False)

    def get(self, node_id: str) -> NodeIdentity | None:
        return self._nodes.get(node_id)


class HeartbeatAgent:
    """Creates signed heartbeat envelopes for an enrolled node."""

    def __init__(self, node_id: str, key: str) -> None:
        self.node_id = node_id
        self.key = key
        self.sequence = 0

    def emit(self, checkpoint_id: str, merkle_root: str, *, now: int | None = None, nonce: str | None = None) -> dict[str, Any]:
        if not isinstance(checkpoint_id, str) or not checkpoint_id:
            raise MeshIdentityError("checkpoint-id-required")
        if not isinstance(merkle_root, str) or not re.fullmatch(r"[0-9a-f]{64}", merkle_root):
            raise MeshIdentityError("invalid-merkle-root")
        self.sequence += 1
        payload = {
            "node_id": self.node_id,
            "sequence": self.sequence,
            "issued_at": int(time.time() if now is None else now),
            "nonce": nonce or secrets.token_hex(16),
            "checkpoint_id": checkpoint_id,
            "merkle_root": merkle_root,
        }
        return {"payload": payload, "signature": _mac(payload, self.key)}


class HeartbeatMonitor:
    """Verifies signatures, freshness, replay resistance, and monotonic sequence."""

    def __init__(self, registry: NodeRegistry, *, max_age_seconds: int = 90, max_clock_skew_seconds: int = 30) -> None:
        if max_age_seconds < 1 or max_clock_skew_seconds < 0:
            raise ValueError("invalid heartbeat timing policy")
        self.registry = registry
        self.max_age_seconds = max_age_seconds
        self.max_clock_skew_seconds = max_clock_skew_seconds
        self._last_sequence: dict[str, int] = {}
        self._seen_nonces: set[tuple[str, str]] = set()
        self._last_seen: dict[str, int] = {}
        self._latest: dict[str, dict[str, Any]] = {}

    def ingest(self, envelope: Mapping[str, Any], *, now: int | None = None) -> dict[str, Any]:
        try:
            payload = envelope["payload"]
            signature = envelope["signature"]
            node_id = payload["node_id"]
            sequence = payload["sequence"]
            issued_at = payload["issued_at"]
            nonce = payload["nonce"]
        except (KeyError, TypeError):
            raise MeshIdentityError("malformed-heartbeat")
        identity = self.registry.get(node_id) if isinstance(node_id, str) else None
        if identity is None:
            raise MeshIdentityError("unknown-node")
        if not identity.enabled:
            raise MeshIdentityError("node-disabled")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
            raise MeshIdentityError("invalid-sequence")
        if isinstance(issued_at, bool) or not isinstance(issued_at, int):
            raise MeshIdentityError("invalid-issued-at")
        if not isinstance(nonce, str) or not re.fullmatch(r"[0-9a-f]{16,128}", nonce):
            raise MeshIdentityError("invalid-nonce")
        if not isinstance(signature, str) or not hmac.compare_digest(signature, _mac(payload, identity.key)):
            raise MeshIdentityError("bad-heartbeat-signature")
        current = int(time.time() if now is None else now)
        age = current - issued_at
        if age > self.max_age_seconds or age < -self.max_clock_skew_seconds:
            raise MeshIdentityError("heartbeat-outside-time-window")
        if sequence <= self._last_sequence.get(node_id, 0):
            raise MeshIdentityError("non-monotonic-sequence")
        nonce_key = (node_id, nonce)
        if nonce_key in self._seen_nonces:
            raise MeshIdentityError("replayed-heartbeat")
        self._last_sequence[node_id] = sequence
        self._seen_nonces.add(nonce_key)
        self._last_seen[node_id] = issued_at
        self._latest[node_id] = dict(payload)
        return {"node_id": node_id, "status": "alive", "sequence": sequence, "issued_at": issued_at}

    def status(self, node_id: str, *, now: int | None = None) -> dict[str, Any]:
        current = int(time.time() if now is None else now)
        identity = self.registry.get(node_id)
        if identity is None:
            return {"node_id": node_id, "status": "unknown", "repair_allowed": False}
        if not identity.enabled:
            return {"node_id": node_id, "status": "disabled", "repair_allowed": False}
        last_seen = self._last_seen.get(node_id)
        if last_seen is None or current - last_seen > self.max_age_seconds:
            return {"node_id": node_id, "status": "offline", "last_seen": last_seen, "repair_allowed": False}
        return {"node_id": node_id, "status": "alive", "last_seen": last_seen, "heartbeat": dict(self._latest[node_id]), "repair_allowed": False}


class RecoveryApprovalGate:
    """Collects distinct steward signatures; authorizes intent, never executes repair."""

    def __init__(self, steward_keys: Mapping[str, str], *, threshold: int = 2) -> None:
        if not steward_keys or threshold < 1 or threshold > len(steward_keys):
            raise ValueError("approval threshold must fit the steward set")
        for key in steward_keys.values():
            if not isinstance(key, str) or len(key) < 32:
                raise MeshIdentityError("steward-key-too-short")
        self.steward_keys = dict(steward_keys)
        self.threshold = threshold

    @staticmethod
    def approval_payload(plan: Mapping[str, Any]) -> dict[str, Any]:
        required = ("plan_id", "node_id", "checkpoint_id", "expires_at")
        if any(not plan.get(field) for field in required):
            raise MeshIdentityError("incomplete-recovery-plan")
        return {field: plan[field] for field in required}

    def sign(self, steward_id: str, plan: Mapping[str, Any]) -> dict[str, str]:
        key = self.steward_keys.get(steward_id)
        if key is None:
            raise MeshIdentityError("unknown-steward")
        return {"steward_id": steward_id, "signature": _mac(self.approval_payload(plan), key)}

    def authorize(self, plan: Mapping[str, Any], approvals: list[Mapping[str, str]], *, now: int | None = None) -> dict[str, Any]:
        payload = self.approval_payload(plan)
        current = int(time.time() if now is None else now)
        expiry = payload["expires_at"]
        if isinstance(expiry, bool) or not isinstance(expiry, int) or expiry <= current:
            raise MeshIdentityError("recovery-plan-expired")
        valid: set[str] = set()
        for approval in approvals:
            steward_id = approval.get("steward_id")
            key = self.steward_keys.get(steward_id)
            signature = approval.get("signature")
            if key is None or not isinstance(signature, str):
                continue
            if hmac.compare_digest(signature, _mac(payload, key)):
                valid.add(steward_id)
        if len(valid) < self.threshold:
            raise MeshIdentityError("insufficient-distinct-steward-approvals")
        return {
            "authorized": True,
            "plan_id": payload["plan_id"],
            "node_id": payload["node_id"],
            "checkpoint_id": payload["checkpoint_id"],
            "approvals": sorted(valid),
            "threshold": self.threshold,
            "execution": "not-performed",
            "scope": "authorization-only",
        }
