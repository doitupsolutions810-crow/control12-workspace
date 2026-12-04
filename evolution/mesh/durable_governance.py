"""Generation 8 durable node governance and tamper-evident signed audit log.

SQLite is a single-writer reference implementation for local/staging use.
It is not a distributed consensus database or a production key-management service.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from node_identity import MeshIdentityError
from asymmetric_identity import key_fingerprint


def canonical_json(value: Mapping[str, Any]) -> bytes:
    return json.dumps(dict(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


@dataclass(frozen=True)
class DurableNode:
    node_id: str
    key_id: str
    public_key_pem: str
    enrolled_at: int
    enabled: bool


class DurableNodeRegistry:
    """SQLite-persisted public-key registry implementing the Generation 7 receiver interface."""

    def __init__(self, database: str | Path, *, audit_signer: Ed25519PrivateKey | None = None) -> None:
        self.database = str(database)
        self.audit_signer = audit_signer
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS mesh_nodes (
                    node_id TEXT PRIMARY KEY,
                    key_id TEXT NOT NULL,
                    public_key_pem TEXT NOT NULL,
                    enrolled_at INTEGER NOT NULL,
                    enabled INTEGER NOT NULL CHECK(enabled IN (0,1))
                );
                CREATE TABLE IF NOT EXISTS revoked_keys (
                    key_id TEXT PRIMARY KEY,
                    node_id TEXT NOT NULL,
                    revoked_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS governance_audit (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    occurred_at INTEGER NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    node_id TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE,
                    signer_public_key TEXT,
                    signature TEXT
                );
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _validate_actor(actor: str) -> None:
        if not isinstance(actor, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:@/-]{1,127}", actor):
            raise MeshIdentityError("valid-audit-actor-required")

    def _append_audit(self, db: sqlite3.Connection, *, actor: str, action: str,
                      node_id: str, details: Mapping[str, Any], now: int) -> dict[str, Any]:
        self._validate_actor(actor)
        previous = db.execute(
            "SELECT event_hash FROM governance_audit ORDER BY event_id DESC LIMIT 1"
        ).fetchone()
        previous_hash = previous["event_hash"] if previous else "0" * 64
        core = {
            "occurred_at": now, "actor": actor, "action": action, "node_id": node_id,
            "details": dict(details), "previous_hash": previous_hash,
        }
        event_hash = hashlib.sha256(canonical_json(core)).hexdigest()
        public_pem = signature = None
        if self.audit_signer is not None:
            public_pem = self.audit_signer.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            ).decode("ascii")
            signature = base64.b64encode(self.audit_signer.sign(bytes.fromhex(event_hash))).decode("ascii")
        cursor = db.execute(
            """INSERT INTO governance_audit
            (occurred_at,actor,action,node_id,details_json,previous_hash,event_hash,signer_public_key,signature)
            VALUES (?,?,?,?,?,?,?,?,?)""",
            (now, actor, action, node_id,
             json.dumps(dict(details), sort_keys=True, separators=(",", ":")),
             previous_hash, event_hash, public_pem, signature),
        )
        return {"event_id": cursor.lastrowid, "event_hash": event_hash, "signed": signature is not None}

    def _mutate(self, operation: Any) -> Any:
        db = self._connect()
        try:
            db.execute("BEGIN IMMEDIATE")
            result = operation(db)
            db.execute("COMMIT")
            return result
        except Exception:
            db.execute("ROLLBACK")
            raise
        finally:
            db.close()

    def enroll(self, node_id: str, public_pem: str, *, approved: bool = False,
               actor: str = "", now: int | None = None) -> DurableNode:
        if approved is not True:
            raise MeshIdentityError("operator-approval-required")
        if not isinstance(node_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{1,127}", node_id):
            raise MeshIdentityError("invalid-node-id")
        key_id = key_fingerprint(public_pem)
        timestamp = int(time.time() if now is None else now)
        def op(db: sqlite3.Connection) -> DurableNode:
            if db.execute("SELECT 1 FROM mesh_nodes WHERE node_id=?", (node_id,)).fetchone():
                raise MeshIdentityError("node-already-enrolled")
            db.execute("INSERT INTO mesh_nodes VALUES (?,?,?,?,1)",
                       (node_id, key_id, public_pem, timestamp))
            self._append_audit(db, actor=actor, action="node.enroll", node_id=node_id,
                               details={"key_id": key_id}, now=timestamp)
            return DurableNode(node_id, key_id, public_pem, timestamp, True)
        return self._mutate(op)

    def rotate(self, node_id: str, new_public_pem: str, *, approved: bool = False,
               actor: str = "", now: int | None = None) -> DurableNode:
        if approved is not True:
            raise MeshIdentityError("operator-approval-required")
        new_id = key_fingerprint(new_public_pem)
        timestamp = int(time.time() if now is None else now)
        def op(db: sqlite3.Connection) -> DurableNode:
            old = db.execute("SELECT * FROM mesh_nodes WHERE node_id=?", (node_id,)).fetchone()
            if old is None:
                raise MeshIdentityError("unknown-node")
            if new_id == old["key_id"]:
                raise MeshIdentityError("rotation-key-unchanged")
            db.execute("INSERT OR IGNORE INTO revoked_keys VALUES (?,?,?)",
                       (old["key_id"], node_id, timestamp))
            db.execute("UPDATE mesh_nodes SET key_id=?,public_key_pem=?,enrolled_at=? WHERE node_id=?",
                       (new_id, new_public_pem, timestamp, node_id))
            self._append_audit(db, actor=actor, action="node.key.rotate", node_id=node_id,
                               details={"old_key_id": old["key_id"], "new_key_id": new_id},
                               now=timestamp)
            return DurableNode(node_id, new_id, new_public_pem, timestamp, bool(old["enabled"]))
        return self._mutate(op)

    def disable(self, node_id: str, *, actor: str, now: int | None = None) -> None:
        timestamp = int(time.time() if now is None else now)
        def op(db: sqlite3.Connection) -> None:
            row = db.execute("SELECT enabled FROM mesh_nodes WHERE node_id=?", (node_id,)).fetchone()
            if row is None:
                raise MeshIdentityError("unknown-node")
            db.execute("UPDATE mesh_nodes SET enabled=0 WHERE node_id=?", (node_id,))
            self._append_audit(db, actor=actor, action="node.disable", node_id=node_id,
                               details={"was_enabled": bool(row["enabled"])}, now=timestamp)
        self._mutate(op)

    def get(self, node_id: str) -> DurableNode | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM mesh_nodes WHERE node_id=?", (node_id,)).fetchone()
        if row is None:
            return None
        return DurableNode(row["node_id"], row["key_id"], row["public_key_pem"],
                           row["enrolled_at"], bool(row["enabled"]))

    def key_revoked(self, key_id: str) -> bool:
        with self._connect() as db:
            return db.execute("SELECT 1 FROM revoked_keys WHERE key_id=?", (key_id,)).fetchone() is not None

    def audit_events(self) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM governance_audit ORDER BY event_id").fetchall()
        events = []
        for row in rows:
            event = dict(row)
            event["details"] = json.loads(event.pop("details_json"))
            events.append(event)
        return events

    def verify_audit(self) -> dict[str, Any]:
        events = self.audit_events()
        previous = "0" * 64
        for event in events:
            core = {
                "occurred_at": event["occurred_at"], "actor": event["actor"],
                "action": event["action"], "node_id": event["node_id"],
                "details": event["details"], "previous_hash": previous,
            }
            expected = hashlib.sha256(canonical_json(core)).hexdigest()
            if event["previous_hash"] != previous or event["event_hash"] != expected:
                return {"valid": False, "events": len(events), "failed_event_id": event["event_id"]}
            if event["signature"]:
                try:
                    public = serialization.load_pem_public_key(event["signer_public_key"].encode("ascii"))
                    if not isinstance(public, Ed25519PublicKey):
                        raise InvalidSignature
                    public.verify(base64.b64decode(event["signature"], validate=True), bytes.fromhex(expected))
                except (ValueError, TypeError, InvalidSignature, UnicodeEncodeError):
                    return {"valid": False, "events": len(events), "failed_event_id": event["event_id"]}
            previous = expected
        return {"valid": True, "events": len(events), "head": previous}
