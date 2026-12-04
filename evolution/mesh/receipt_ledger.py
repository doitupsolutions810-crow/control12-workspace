"""Generation 18 durable execution-receipt ledger and fail-closed sandbox contract.

The ledger stores only signed receipt metadata. The sandbox adapter is a preflight
contract: it does not launch containers or execute artifacts.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Protocol

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


class DurableReceiptError(ValueError):
    """Receipt, ledger, or isolation contract validation failed."""


class SandboxAdapterError(ValueError):
    """The OS sandbox boundary is absent or its preflight failed."""


def _identifier(value: object, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value
    ):
        raise DurableReceiptError("invalid-" + field)
    return value


def _digest(value: object, field: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise DurableReceiptError("invalid-" + field)
    return value


def _canonical(value: Mapping[str, object]) -> bytes:
    return json.dumps(
        dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")


def _receipt_digest(payload: Mapping[str, object], signature_hex: str) -> str:
    envelope = {"payload": dict(payload), "signature": signature_hex}
    return hashlib.sha256(_canonical(envelope)).hexdigest()


class ReceiptLedger:
    """SQLite append-only receipt store with a tamper-evident event hash chain.

    SQLite transactions serialize writers. UNIQUE(worker_id, nonce) is the durable
    replay barrier; table triggers reject ordinary UPDATE/DELETE operations.
    """

    GENESIS = "0" * 64

    def __init__(self, database: str | Path):
        self.database = str(database)
        db = self._connect()
        try:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS receipt_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    worker_id TEXT NOT NULL,
                    nonce TEXT NOT NULL,
                    task_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    issued_at INTEGER NOT NULL,
                    accepted_at INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    signature_hex TEXT NOT NULL,
                    receipt_digest TEXT NOT NULL UNIQUE,
                    previous_event_digest TEXT NOT NULL,
                    event_digest TEXT NOT NULL UNIQUE,
                    UNIQUE(worker_id, nonce)
                );
                CREATE INDEX IF NOT EXISTS receipt_task_idx
                    ON receipt_events(tenant_id, task_id, event_id);
                CREATE TRIGGER IF NOT EXISTS receipt_events_no_update
                BEFORE UPDATE ON receipt_events
                BEGIN
                    SELECT RAISE(ABORT, 'receipt ledger is append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS receipt_events_no_delete
                BEFORE DELETE ON receipt_events
                BEGIN
                    SELECT RAISE(ABORT, 'receipt ledger is append-only');
                END;
                """
            )
        finally:
            db.close()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database, timeout=30, isolation_level=None, check_same_thread=False
        )
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=30000")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _append_verified(
        self,
        payload: Mapping[str, object],
        signature_hex: str,
        *,
        accepted_at: int,
    ) -> dict:
        payload_dict = dict(payload)
        payload_json = json.dumps(
            payload_dict, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        )
        receipt_digest = _receipt_digest(payload_dict, signature_hex)
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute(
                "SELECT event_digest FROM receipt_events ORDER BY event_id DESC LIMIT 1"
            ).fetchone()
            previous_digest = previous["event_digest"] if previous else self.GENESIS
            core = {
                "accepted_at": accepted_at,
                "payload": payload_dict,
                "previous_event_digest": previous_digest,
                "receipt_digest": receipt_digest,
                "signature": signature_hex,
            }
            event_digest = hashlib.sha256(_canonical(core)).hexdigest()
            cursor = db.execute(
                """
                INSERT INTO receipt_events(
                    worker_id, nonce, task_id, tenant_id, issued_at, accepted_at,
                    payload_json, signature_hex, receipt_digest,
                    previous_event_digest, event_digest
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    payload_dict["worker_id"], payload_dict["nonce"],
                    payload_dict["task_id"], payload_dict["tenant_id"],
                    payload_dict["issued_at"], accepted_at, payload_json,
                    signature_hex, receipt_digest, previous_digest, event_digest,
                ),
            )
            event_id = cursor.lastrowid
            db.execute("COMMIT")
            return {
                "event_id": event_id,
                "receipt_digest": receipt_digest,
                "event_digest": event_digest,
            }
        except sqlite3.IntegrityError as exc:
            try:
                db.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise DurableReceiptError("execution-receipt-replay") from exc
        except Exception:
            try:
                db.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            db.close()

    def events_for_task(
        self, task_id: str, tenant_id: str, *, limit: int = 100
    ) -> list[dict]:
        task_id = _identifier(task_id, "task-id")
        tenant_id = _identifier(tenant_id, "tenant-id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise DurableReceiptError("invalid-ledger-limit")
        db = self._connect()
        try:
            rows = db.execute(
                """
                SELECT event_id, worker_id, nonce, task_id, tenant_id, issued_at,
                       accepted_at, payload_json, signature_hex, receipt_digest,
                       previous_event_digest, event_digest
                FROM receipt_events
                WHERE task_id=? AND tenant_id=?
                ORDER BY event_id DESC LIMIT ?
                """,
                (task_id, tenant_id, limit),
            ).fetchall()
            results = []
            for row in rows:
                item = dict(row)
                item["payload"] = json.loads(item.pop("payload_json"))
                results.append(item)
            return results
        finally:
            db.close()

    def verify_chain(self) -> dict:
        """Recompute every receipt and event digest in insertion order."""
        db = self._connect()
        try:
            rows = db.execute(
                "SELECT * FROM receipt_events ORDER BY event_id ASC"
            ).fetchall()
        finally:
            db.close()

        previous_digest = self.GENESIS
        for row in rows:
            try:
                payload = json.loads(row["payload_json"])
                if not isinstance(payload, dict):
                    raise ValueError("payload-not-object")
                receipt_digest = _receipt_digest(payload, row["signature_hex"])
                core = {
                    "accepted_at": row["accepted_at"],
                    "payload": payload,
                    "previous_event_digest": previous_digest,
                    "receipt_digest": receipt_digest,
                    "signature": row["signature_hex"],
                }
                event_digest = hashlib.sha256(_canonical(core)).hexdigest()
                valid = (
                    row["previous_event_digest"] == previous_digest
                    and row["receipt_digest"] == receipt_digest
                    and row["event_digest"] == event_digest
                    and payload.get("worker_id") == row["worker_id"]
                    and payload.get("nonce") == row["nonce"]
                    and payload.get("task_id") == row["task_id"]
                    and payload.get("tenant_id") == row["tenant_id"]
                    and payload.get("issued_at") == row["issued_at"]
                )
            except (KeyError, TypeError, ValueError, UnicodeError):
                valid = False
                event_digest = ""
            if not valid:
                return {
                    "valid": False,
                    "events": len(rows),
                    "verified_events": max(0, int(row["event_id"]) - 1),
                    "error_event_id": row["event_id"],
                    "last_event_digest": previous_digest,
                }
            previous_digest = event_digest

        return {
            "valid": True,
            "events": len(rows),
            "verified_events": len(rows),
            "error_event_id": None,
            "last_event_digest": previous_digest,
        }


class DurableExecutionReceiptVerifier:
    """Verify Gen17 receipts and persist nonce acceptance before returning success."""

    def __init__(
        self,
        worker_keys: Mapping[str, str],
        ledger: ReceiptLedger,
        *,
        max_clock_skew_seconds: int = 60,
    ):
        if isinstance(max_clock_skew_seconds, bool) or max_clock_skew_seconds < 0:
            raise DurableReceiptError("invalid-clock-skew")
        self.worker_keys = dict(worker_keys)
        self.ledger = ledger
        self.max_clock_skew_seconds = max_clock_skew_seconds

    def verify(
        self,
        receipt: Mapping[str, object],
        *,
        expected_task_id: str,
        expected_tenant_id: str,
        expected_input_digest: str,
        expected_policy_digest: str,
        now: int | None = None,
    ) -> dict:
        try:
            payload = receipt["payload"]
            signature_hex = receipt["signature"]
            if not isinstance(payload, Mapping) or not isinstance(signature_hex, str):
                raise DurableReceiptError("malformed-execution-receipt")

            worker_id = _identifier(payload.get("worker_id"), "worker-id")
            nonce = _identifier(payload.get("nonce"), "receipt-nonce")
            task_id = _identifier(payload.get("task_id"), "task-id")
            tenant_id = _identifier(payload.get("tenant_id"), "tenant-id")
            workload = _identifier(payload.get("workload"), "workload")
            issued_at = payload.get("issued_at")
            if isinstance(issued_at, bool) or not isinstance(issued_at, int):
                raise DurableReceiptError("invalid-receipt-time")

            input_digest = _digest(payload.get("input_digest"), "input-digest")
            output_digest = _digest(payload.get("output_digest"), "output-digest")
            policy_digest = _digest(payload.get("policy_digest"), "policy-digest")
            if payload.get("status") != "completed":
                raise DurableReceiptError("execution-not-completed")
            if workload not in {"sha256", "json-validate"}:
                raise DurableReceiptError("unsupported-receipt-workload")

            for field, maximum in (
                ("runtime_ms", 2_000),
                ("input_bytes", 1_048_576),
                ("output_bytes", 1_048_576),
            ):
                value = payload.get(field)
                if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= maximum:
                    raise DurableReceiptError("invalid-receipt-" + field)

            expected_task_id = _identifier(expected_task_id, "expected-task-id")
            expected_tenant_id = _identifier(expected_tenant_id, "expected-tenant-id")
            expected_input_digest = _digest(expected_input_digest, "expected-input-digest")
            expected_policy_digest = _digest(expected_policy_digest, "expected-policy-digest")
            if task_id != expected_task_id or tenant_id != expected_tenant_id:
                raise DurableReceiptError("receipt-scope-mismatch")
            if input_digest != expected_input_digest:
                raise DurableReceiptError("receipt-input-mismatch")
            if policy_digest != expected_policy_digest:
                raise DurableReceiptError("receipt-policy-mismatch")

            if not re.fullmatch(r"[0-9a-f]{128}", signature_hex):
                raise DurableReceiptError("invalid-execution-receipt")
            public_pem = self.worker_keys.get(worker_id)
            if public_pem is None:
                raise DurableReceiptError("worker-key-not-trusted")
            public = serialization.load_pem_public_key(public_pem.encode("ascii"))
            if not isinstance(public, Ed25519PublicKey):
                raise DurableReceiptError("ed25519-public-key-required")
            public.verify(bytes.fromhex(signature_hex), _canonical(payload))
        except DurableReceiptError:
            raise
        except (KeyError, ValueError, TypeError, UnicodeError, InvalidSignature) as exc:
            raise DurableReceiptError("invalid-execution-receipt") from exc

        current = int(time.time() if now is None else now)
        if abs(current - issued_at) > self.max_clock_skew_seconds:
            raise DurableReceiptError("receipt-outside-time-window")

        persisted = self.ledger._append_verified(
            payload, signature_hex, accepted_at=current
        )
        return {
            "verified": True,
            "worker_id": worker_id,
            "task_id": task_id,
            "tenant_id": tenant_id,
            "output_digest": output_digest,
            "policy_digest": policy_digest,
            **persisted,
        }


@dataclass(frozen=True)
class IsolationProfile:
    """Required OCI-style isolation settings; limits are bounded by this contract."""

    image_digest: str
    seccomp_profile_digest: str
    memory_limit_bytes: int = 268_435_456
    cpu_quota_micros: int = 100_000
    pids_limit: int = 64
    wall_timeout_seconds: int = 10
    network_disabled: bool = True
    read_only_rootfs: bool = True
    no_new_privileges: bool = True
    non_root: bool = True

    def __post_init__(self):
        if not isinstance(self.image_digest, str) or not re.fullmatch(
            r"sha256:[0-9a-f]{64}", self.image_digest
        ):
            raise SandboxAdapterError("immutable-image-digest-required")
        if not isinstance(self.seccomp_profile_digest, str) or not re.fullmatch(
            r"[0-9a-f]{64}", self.seccomp_profile_digest
        ):
            raise SandboxAdapterError("seccomp-profile-digest-required")
        bounded = (
            ("memory", self.memory_limit_bytes, 67_108_864, 2_147_483_648),
            ("cpu", self.cpu_quota_micros, 10_000, 1_000_000),
            ("pids", self.pids_limit, 1, 256),
            ("timeout", self.wall_timeout_seconds, 1, 120),
        )
        for label, value, lower, upper in bounded:
            if isinstance(value, bool) or not isinstance(value, int) or not lower <= value <= upper:
                raise SandboxAdapterError("invalid-" + label + "-limit")
        for name in ("network_disabled", "read_only_rootfs", "no_new_privileges", "non_root"):
            if getattr(self, name) is not True:
                raise SandboxAdapterError("unsafe-isolation-profile-" + name.replace("_", "-"))

    @property
    def profile_digest(self) -> str:
        return hashlib.sha256(_canonical({
            "image_digest": self.image_digest,
            "seccomp_profile_digest": self.seccomp_profile_digest,
            "memory_limit_bytes": self.memory_limit_bytes,
            "cpu_quota_micros": self.cpu_quota_micros,
            "pids_limit": self.pids_limit,
            "wall_timeout_seconds": self.wall_timeout_seconds,
            "network_disabled": self.network_disabled,
            "read_only_rootfs": self.read_only_rootfs,
            "no_new_privileges": self.no_new_privileges,
            "non_root": self.non_root,
        })).hexdigest()


class SandboxBackendProbe(Protocol):
    """A separately reviewed backend adapter must inspect effective runtime settings."""

    def inspect(self, profile: IsolationProfile) -> Mapping[str, object]:
        ...


class FailClosedSandboxAdapter:
    """Preflight-only gate. No backend means no authorization and no host fallback."""

    REQUIRED_ASSERTIONS = (
        "process_isolated",
        "network_disabled",
        "read_only_rootfs",
        "no_new_privileges",
        "non_root",
        "resource_limits_enforced",
    )

    def __init__(
        self,
        profile: IsolationProfile,
        backend: SandboxBackendProbe | None = None,
    ):
        self.profile = profile
        self.backend = backend

    def preflight(self) -> dict:
        if self.backend is None:
            raise SandboxAdapterError("sandbox-backend-unavailable")
        try:
            evidence = self.backend.inspect(self.profile)
        except Exception as exc:
            raise SandboxAdapterError("sandbox-backend-probe-failed") from exc
        if not isinstance(evidence, Mapping):
            raise SandboxAdapterError("invalid-sandbox-evidence")
        if evidence.get("ready") is not True:
            raise SandboxAdapterError("sandbox-backend-not-ready")
        if evidence.get("profile_digest") != self.profile.profile_digest:
            raise SandboxAdapterError("sandbox-profile-mismatch")
        for assertion in self.REQUIRED_ASSERTIONS:
            if evidence.get(assertion) is not True:
                raise SandboxAdapterError("sandbox-isolation-unverified-" + assertion)
        return {
            "ready": True,
            "profile_digest": self.profile.profile_digest,
            "backend_id": evidence.get("backend_id", "unidentified"),
            "preflight_only": True,
            "execution_started": False,
        }
