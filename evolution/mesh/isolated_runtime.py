"""Generation 17 policy-gated, non-shell worker runtime reference implementation.

Only built-in deterministic handlers are executable. No shell, subprocess, URL,
filesystem path, dynamic import, or user-supplied code execution is provided.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from dataclasses import dataclass
from typing import Callable, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


class RuntimePolicyError(ValueError):
    """A workload or artifact violates the worker's local execution policy."""


def _identifier(value: object, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value):
        raise RuntimePolicyError("invalid-" + field)
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise RuntimePolicyError("invalid-" + field)
    return value


def canonical_bytes(value: Mapping[str, object]) -> bytes:
    return json.dumps(dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def public_key_pem(key: Ed25519PrivateKey) -> str:
    return key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("ascii")


@dataclass(frozen=True)
class RuntimePolicy:
    """Local allowlist and hard ceilings; callers cannot raise limits per task."""
    allowed_workloads: frozenset[str] = frozenset({"sha256", "json-validate"})
    max_input_bytes: int = 1_048_576
    max_output_bytes: int = 1_048_576
    max_runtime_ms: int = 2_000
    allowed_tenants: frozenset[str] = frozenset()

    def __post_init__(self):
        supported = {"sha256", "json-validate"}
        if not self.allowed_workloads or not self.allowed_workloads <= supported:
            raise RuntimePolicyError("unsupported-workload-policy")
        if not (1 <= self.max_input_bytes <= 1_048_576):
            raise RuntimePolicyError("invalid-input-budget")
        if not (1 <= self.max_output_bytes <= 1_048_576):
            raise RuntimePolicyError("invalid-output-budget")
        if not (1 <= self.max_runtime_ms <= 2_000):
            raise RuntimePolicyError("invalid-runtime-budget")
        for tenant in self.allowed_tenants:
            _identifier(tenant, "tenant-id")


def _sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).hexdigest().encode("ascii")


def _json_validate(data: bytes) -> bytes:
    try:
        parsed = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimePolicyError("invalid-json-artifact") from exc
    return json.dumps(parsed, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


_HANDLERS: dict[str, Callable[[bytes], bytes]] = {
    "sha256": _sha256,
    "json-validate": _json_validate,
}


class SafeWorkerRuntime:
    """Executes only named built-ins against caller-supplied bounded bytes."""

    def __init__(self, worker_id: str, private_key: Ed25519PrivateKey,
                 policy: RuntimePolicy):
        self.worker_id = _identifier(worker_id, "worker-id")
        if not isinstance(private_key, Ed25519PrivateKey):
            raise RuntimePolicyError("ed25519-private-key-required")
        self.private_key = private_key
        self.policy = policy
        self.policy_digest = hashlib.sha256(canonical_bytes({
            "allowed_workloads": sorted(policy.allowed_workloads),
            "max_input_bytes": policy.max_input_bytes,
            "max_output_bytes": policy.max_output_bytes,
            "max_runtime_ms": policy.max_runtime_ms,
            "allowed_tenants": sorted(policy.allowed_tenants),
        })).hexdigest()

    def execute(self, *, task_id: str, tenant_id: str, workload: str,
                artifact: bytes, expected_input_digest: str,
                now: int | None = None) -> dict:
        task_id = _identifier(task_id, "task-id")
        tenant_id = _identifier(tenant_id, "tenant-id")
        _digest(expected_input_digest, "input-digest")
        if self.policy.allowed_tenants and tenant_id not in self.policy.allowed_tenants:
            raise RuntimePolicyError("tenant-not-allowed")
        if workload not in self.policy.allowed_workloads or workload not in _HANDLERS:
            raise RuntimePolicyError("workload-not-allowed")
        if not isinstance(artifact, bytes):
            raise RuntimePolicyError("artifact-must-be-bytes")
        if len(artifact) > self.policy.max_input_bytes:
            raise RuntimePolicyError("input-budget-exceeded")
        actual_digest = hashlib.sha256(artifact).hexdigest()
        if actual_digest != expected_input_digest:
            raise RuntimePolicyError("input-digest-mismatch")

        started = time.monotonic()
        output = _HANDLERS[workload](artifact)
        elapsed_ms = int((time.monotonic() - started) * 1000)
        if elapsed_ms > self.policy.max_runtime_ms:
            raise RuntimePolicyError("runtime-budget-exceeded")
        if len(output) > self.policy.max_output_bytes:
            raise RuntimePolicyError("output-budget-exceeded")

        issued_at = int(time.time() if now is None else now)
        payload = {
            "worker_id": self.worker_id,
            "task_id": task_id,
            "tenant_id": tenant_id,
            "workload": workload,
            "input_digest": actual_digest,
            "output_digest": hashlib.sha256(output).hexdigest(),
            "policy_digest": self.policy_digest,
            "issued_at": issued_at,
            "nonce": uuid.uuid4().hex,
            "status": "completed",
            "runtime_ms": elapsed_ms,
            "input_bytes": len(artifact),
            "output_bytes": len(output),
        }
        signature = self.private_key.sign(canonical_bytes(payload)).hex()
        return {"payload": payload, "signature": signature, "output": output}


class ExecutionReceiptVerifier:
    """Verifies worker receipts and rejects replayed receipt nonces."""

    def __init__(self, worker_keys: Mapping[str, str], *, max_clock_skew_seconds: int = 60):
        self.worker_keys = dict(worker_keys)
        self.max_clock_skew_seconds = max_clock_skew_seconds
        self._seen: set[tuple[str, str]] = set()

    def verify(self, receipt: Mapping[str, object], *, expected_task_id: str,
               expected_tenant_id: str, expected_input_digest: str,
               expected_policy_digest: str, now: int | None = None) -> dict:
        try:
            payload = receipt["payload"]
            signature_hex = receipt["signature"]
            if not isinstance(payload, Mapping) or not isinstance(signature_hex, str):
                raise RuntimePolicyError("malformed-execution-receipt")
            worker_id = _identifier(payload.get("worker_id"), "worker-id")
            nonce = _identifier(payload.get("nonce"), "receipt-nonce")
            task_id = _identifier(payload.get("task_id"), "task-id")
            tenant_id = _identifier(payload.get("tenant_id"), "tenant-id")
            issued_at = payload.get("issued_at")
            if isinstance(issued_at, bool) or not isinstance(issued_at, int):
                raise RuntimePolicyError("invalid-receipt-time")
            _digest(payload.get("input_digest"), "input-digest")
            _digest(payload.get("output_digest"), "output-digest")
            _digest(payload.get("policy_digest"), "policy-digest")
            if payload.get("status") != "completed":
                raise RuntimePolicyError("execution-not-completed")
            if task_id != expected_task_id or tenant_id != expected_tenant_id:
                raise RuntimePolicyError("receipt-scope-mismatch")
            if payload["input_digest"] != expected_input_digest:
                raise RuntimePolicyError("receipt-input-mismatch")
            if payload["policy_digest"] != expected_policy_digest:
                raise RuntimePolicyError("receipt-policy-mismatch")
            public_pem = self.worker_keys.get(worker_id)
            if public_pem is None:
                raise RuntimePolicyError("worker-key-not-trusted")
            public = serialization.load_pem_public_key(public_pem.encode("ascii"))
            if not isinstance(public, Ed25519PublicKey):
                raise RuntimePolicyError("ed25519-public-key-required")
            public.verify(bytes.fromhex(signature_hex), canonical_bytes(payload))
        except RuntimePolicyError:
            raise
        except (KeyError, ValueError, TypeError, UnicodeEncodeError, InvalidSignature) as exc:
            raise RuntimePolicyError("invalid-execution-receipt") from exc

        current = int(time.time() if now is None else now)
        if abs(current - issued_at) > self.max_clock_skew_seconds:
            raise RuntimePolicyError("receipt-outside-time-window")
        replay_key = (worker_id, nonce)
        if replay_key in self._seen:
            raise RuntimePolicyError("execution-receipt-replay")
        self._seen.add(replay_key)
        return {"verified": True, "worker_id": worker_id, "task_id": task_id,
                "output_digest": payload["output_digest"], "policy_digest": payload["policy_digest"]}


def verify_output_digest(receipt: Mapping[str, object], output: bytes) -> bool:
    """Bind returned artifact bytes to the signed output digest."""
    try:
        payload = receipt["payload"]
        return hashlib.sha256(output).hexdigest() == payload["output_digest"]
    except (KeyError, TypeError):
        return False
