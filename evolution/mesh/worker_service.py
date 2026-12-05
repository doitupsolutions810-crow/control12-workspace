"""Generation 15 durable worker queue with signed, replay-protected worker requests.

The queue transports task metadata and content digests only. It never executes payloads.
Generation 21 wires Brier allocation decisions into claim ordering: lease-first
programs surface first, parked programs are skipped, adversarial audits elevate.
"""
from __future__ import annotations
import hashlib, json, re, sqlite3, time, uuid
from pathlib import Path
from typing import Callable, Iterable, Optional
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

class WorkerServiceError(ValueError): pass

def _id(value, label):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", value):
        raise WorkerServiceError("invalid-" + label)
    return value

def canonical(value):
    return json.dumps(dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()

def public_key_pem(key):
    return key.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()

class DurableWorkerService:
    """SQLite single-writer queue; deploy behind an authenticated TLS/API gateway."""
    PARK_FLOOR = -100

    def __init__(self, database: str | Path, *, lease_seconds: int = 60,
                 max_clock_skew_seconds: int = 30,
                 allocation_resolver: Optional[Callable] = None):
        if lease_seconds < 5 or max_clock_skew_seconds < 0:
            raise WorkerServiceError("invalid-service-timing")
        self.database = str(database)
        self.lease_seconds = lease_seconds
        self.max_clock_skew_seconds = max_clock_skew_seconds
        self.allocation_resolver = allocation_resolver
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS workers(
              worker_id TEXT PRIMARY KEY, public_key TEXT NOT NULL,
              capabilities_json TEXT NOT NULL, tenants_json TEXT NOT NULL,
              enabled INTEGER NOT NULL, enrolled_at INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks(
              task_id TEXT PRIMARY KEY, tenant_id TEXT NOT NULL,
              required_json TEXT NOT NULL, payload_digest TEXT NOT NULL,
              state TEXT NOT NULL, created_at INTEGER NOT NULL,
              lease_owner TEXT, lease_token TEXT, lease_until INTEGER,
              attempts INTEGER NOT NULL DEFAULT 0, result_digest TEXT,
              completed_at INTEGER, idempotency_key TEXT NOT NULL,
              allocation_priority INTEGER NOT NULL DEFAULT 0,
              allocation_action TEXT,
              UNIQUE(tenant_id, idempotency_key)
            );
            CREATE INDEX IF NOT EXISTS task_claim_idx ON tasks(state, created_at);
            CREATE INDEX IF NOT EXISTS task_alloc_idx ON tasks(state, allocation_priority DESC, created_at);
            CREATE TABLE IF NOT EXISTS worker_nonces(
              worker_id TEXT NOT NULL, nonce TEXT NOT NULL, used_at INTEGER NOT NULL,
              PRIMARY KEY(worker_id, nonce)
            );
            CREATE TABLE IF NOT EXISTS allocation_log(
              task_id TEXT NOT NULL, tenant_id TEXT NOT NULL,
              priority INTEGER NOT NULL, action TEXT NOT NULL,
              actor TEXT NOT NULL, sealed_at INTEGER NOT NULL,
              entry_hash TEXT NOT NULL
            );
            """)
            self._migrate(db)

    def _migrate(self, db):
        cols = {row[1] for row in db.execute("PRAGMA table_info(tasks)").fetchall()}
        if "allocation_priority" not in cols:
            db.execute("ALTER TABLE tasks ADD COLUMN allocation_priority INTEGER NOT NULL DEFAULT 0")
        if "allocation_action" not in cols:
            db.execute("ALTER TABLE tasks ADD COLUMN allocation_action TEXT")

    def _connect(self):
        db = sqlite3.connect(self.database, timeout=15, isolation_level="IMMEDIATE")
        db.row_factory = sqlite3.Row
        return db

    def enroll_worker(self, worker_id: str, public_key: str, capabilities: Iterable[str],
                      tenants: Iterable[str], *, approved: bool, actor: str, now: int | None = None):
        worker_id, actor = _id(worker_id, "worker-id"), _id(actor, "actor")
        if approved is not True:
            raise WorkerServiceError("operator-approval-required")
        try:
            key = serialization.load_pem_public_key(public_key.encode())
        except Exception as exc:
            raise WorkerServiceError("invalid-worker-public-key") from exc
        if not isinstance(key, Ed25519PublicKey):
            raise WorkerServiceError("ed25519-worker-key-required")
        caps = sorted({_id(x, "capability") for x in capabilities})
        tenant_ids = sorted({_id(x, "tenant-id") for x in tenants})
        if not caps or not tenant_ids:
            raise WorkerServiceError("worker-capabilities-and-tenants-required")
        with self._connect() as db:
            try:
                db.execute("INSERT INTO workers VALUES(?,?,?,?,?,?)",
                           (worker_id, public_key, json.dumps(caps), json.dumps(tenant_ids),
                            1, int(time.time() if now is None else now)))
            except sqlite3.IntegrityError as exc:
                raise WorkerServiceError("worker-already-enrolled") from exc
        return {"worker_id": worker_id, "enabled": True, "capabilities": caps, "tenants": tenant_ids}

    def disable_worker(self, worker_id: str, *, approved: bool, actor: str):
        if approved is not True:
            raise WorkerServiceError("operator-approval-required")
        worker_id, actor = _id(worker_id, "worker-id"), _id(actor, "actor")
        with self._connect() as db:
            cur = db.execute("UPDATE workers SET enabled=0 WHERE worker_id=?", (worker_id,))
            if cur.rowcount != 1:
                raise WorkerServiceError("unknown-worker")
            db.execute("UPDATE tasks SET state='queued',lease_owner=NULL,lease_token=NULL,lease_until=NULL WHERE lease_owner=? AND state='leased'", (worker_id,))
        return {"worker_id": worker_id, "enabled": False}

    def submit(self, task_id: str, tenant_id: str, required_capabilities: Iterable[str],
               payload_digest: str, *, idempotency_key: str, now: int | None = None):
        task_id, tenant_id = _id(task_id, "task-id"), _id(tenant_id, "tenant-id")
        idempotency_key = _id(idempotency_key, "idempotency-key")
        caps = sorted({_id(x, "capability") for x in required_capabilities})
        if not re.fullmatch(r"[0-9a-f]{64}", payload_digest):
            raise WorkerServiceError("invalid-payload-digest")
        with self._connect() as db:
            existing = db.execute("SELECT * FROM tasks WHERE tenant_id=? AND idempotency_key=?",
                                  (tenant_id, idempotency_key)).fetchone()
            if existing:
                if existing["payload_digest"] != payload_digest or existing["task_id"] != task_id:
                    raise WorkerServiceError("idempotency-key-conflict")
                return {"task_id": task_id, "state": existing["state"], "duplicate": True}
            try:
                db.execute("INSERT INTO tasks(task_id,tenant_id,required_json,payload_digest,state,created_at,idempotency_key) VALUES(?,?,?,?,?,?,?)",
                           (task_id, tenant_id, json.dumps(caps), payload_digest, "queued",
                            int(time.time() if now is None else now), idempotency_key))
            except sqlite3.IntegrityError as exc:
                raise WorkerServiceError("duplicate-task-id") from exc
        return {"task_id": task_id, "state": "queued", "duplicate": False}

    def set_allocation(self, task_id: str, tenant_id: str, *, priority: int, action: str,
                       actor: str, now: int | None = None):
        """Stamp a Brier allocation decision onto a queued task and seal it."""
        task_id, tenant_id, actor = _id(task_id, "task-id"), _id(tenant_id, "tenant-id"), _id(actor, "actor")
        action = _id(action, "allocation-action")
        current = int(time.time() if now is None else now)
        entry = {"task_id": task_id, "tenant_id": tenant_id, "priority": priority,
                 "action": action, "actor": actor, "sealed_at": current}
        entry_hash = hashlib.sha256(canonical(entry)).hexdigest()
        with self._connect() as db:
            cur = db.execute("UPDATE tasks SET allocation_priority=?, allocation_action=? WHERE task_id=? AND tenant_id=? AND state='queued'",
                             (priority, action, task_id, tenant_id))
            if cur.rowcount != 1:
                raise WorkerServiceError("task-not-queued-or-missing")
            db.execute("INSERT INTO allocation_log VALUES(?,?,?,?,?,?,?)",
                       (task_id, tenant_id, priority, action, actor, current, entry_hash))
        return {"task_id": task_id, "priority": priority, "action": action, "entry_hash": entry_hash}

    def _authenticate(self, envelope, *, now: int | None = None):
        try:
            payload = envelope["payload"]
            worker_id = _id(payload["worker_id"], "worker-id")
            signature = bytes.fromhex(envelope["signature"])
            timestamp, nonce = payload["timestamp"], _id(payload["nonce"], "nonce")
            if isinstance(timestamp, bool) or not isinstance(timestamp, int):
                raise WorkerServiceError("invalid-worker-timestamp")
        except WorkerServiceError:
            raise
        except Exception as exc:
            raise WorkerServiceError("malformed-worker-envelope") from exc
        current = int(time.time() if now is None else now)
        if abs(current - timestamp) > self.max_clock_skew_seconds:
            raise WorkerServiceError("worker-request-outside-time-window")
        with self._connect() as db:
            worker = db.execute("SELECT * FROM workers WHERE worker_id=?", (worker_id,)).fetchone()
            if worker is None or not worker["enabled"]:
                raise WorkerServiceError("worker-not-authorized")
            try:
                serialization.load_pem_public_key(worker["public_key"].encode()).verify(signature, canonical(payload))
            except (InvalidSignature, ValueError, TypeError) as exc:
                raise WorkerServiceError("bad-worker-signature") from exc
            try:
                db.execute("INSERT INTO worker_nonces VALUES(?,?,?)", (worker_id, nonce, current))
            except sqlite3.IntegrityError as exc:
                raise WorkerServiceError("worker-request-replay") from exc
        return worker, payload

    def claim(self, envelope, *, now: int | None = None):
        worker, payload = self._authenticate(envelope, now=now)
        if payload.get("action") != "claim":
            raise WorkerServiceError("worker-action-mismatch")
        current = int(time.time() if now is None else now)
        caps, tenants = set(json.loads(worker["capabilities_json"])), set(json.loads(worker["tenants_json"]))
        with self._connect() as db:
            db.execute("UPDATE tasks SET state='queued',lease_owner=NULL,lease_token=NULL,lease_until=NULL WHERE state='leased' AND lease_until<=?", (current,))
            rows = db.execute(
                "SELECT * FROM tasks WHERE state='queued' ORDER BY allocation_priority DESC, created_at, task_id"
            ).fetchall()
            for task in rows:
                if task["allocation_priority"] <= self.PARK_FLOOR:
                    continue
                if task["tenant_id"] not in tenants or not set(json.loads(task["required_json"])) <= caps:
                    continue
                token = uuid.uuid4().hex
                until = current + self.lease_seconds
                db.execute("UPDATE tasks SET state='leased',lease_owner=?,lease_token=?,lease_until=?,attempts=attempts+1 WHERE task_id=? AND state='queued'",
                           (worker["worker_id"], token, until, task["task_id"]))
                return {"task_id": task["task_id"], "tenant_id": task["tenant_id"],
                        "required_capabilities": json.loads(task["required_json"]),
                        "payload_digest": task["payload_digest"], "lease_token": token,
                        "lease_until": until, "attempt": task["attempts"] + 1,
                        "allocation_priority": task["allocation_priority"],
                        "allocation_action": task["allocation_action"]}
        return None

    def heartbeat(self, envelope, *, now: int | None = None):
        worker, payload = self._authenticate(envelope, now=now)
        if payload.get("action") != "heartbeat":
            raise WorkerServiceError("worker-action-mismatch")
        task_id, token = _id(payload.get("task_id"), "task-id"), payload.get("lease_token")
        current = int(time.time() if now is None else now)
        with self._connect() as db:
            cur = db.execute("UPDATE tasks SET lease_until=? WHERE task_id=? AND state='leased' AND lease_owner=? AND lease_token=? AND lease_until>?",
                             (current+self.lease_seconds, task_id, worker["worker_id"], token, current))
            if cur.rowcount != 1:
                raise WorkerServiceError("lease-not-owned-or-expired")
        return {"task_id": task_id, "lease_until": current+self.lease_seconds}

    def complete(self, envelope, *, now: int | None = None):
        worker, payload = self._authenticate(envelope, now=now)
        if payload.get("action") != "complete":
            raise WorkerServiceError("worker-action-mismatch")
        task_id, token = _id(payload.get("task_id"), "task-id"), payload.get("lease_token")
        digest = payload.get("result_digest")
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise WorkerServiceError("invalid-result-digest")
        current = int(time.time() if now is None else now)
        with self._connect() as db:
            cur = db.execute("UPDATE tasks SET state='completed',result_digest=?,completed_at=?,lease_owner=NULL,lease_token=NULL,lease_until=NULL WHERE task_id=? AND state='leased' AND lease_owner=? AND lease_token=? AND lease_until>?",
                             (digest, current, task_id, worker["worker_id"], token, current))
            if cur.rowcount != 1:
                raise WorkerServiceError("lease-not-owned-or-expired")
        return {"task_id": task_id, "state": "completed", "result_digest": digest}

    def task_status(self, task_id: str, tenant_id: str):
        task_id, tenant_id = _id(task_id, "task-id"), _id(tenant_id, "tenant-id")
        with self._connect() as db:
            row = db.execute("SELECT task_id,tenant_id,payload_digest,state,created_at,attempts,result_digest,completed_at,allocation_priority,allocation_action FROM tasks WHERE task_id=? AND tenant_id=?",
                             (task_id, tenant_id)).fetchone()
        if row is None:
            raise WorkerServiceError("task-not-found")
        return dict(row)

def signed_request(worker_id, action, private_key, *, now=None, **fields):
    payload = {"worker_id": _id(worker_id, "worker-id"), "action": action,
               "timestamp": int(time.time() if now is None else now),
               "nonce": uuid.uuid4().hex, **fields}
    return {"payload": payload, "signature": private_key.sign(canonical(payload)).hex()}
