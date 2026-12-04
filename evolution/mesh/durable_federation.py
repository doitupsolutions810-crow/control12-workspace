"""Generation 6 durable heartbeat ledger and opt-in TLS federation receiver."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import sqlite3
import ssl
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Mapping

from node_identity import MeshIdentityError, NodeRegistry, _mac


class DurableHeartbeatStore:
    """SQLite-backed append-only event ledger with restart-safe replay checks."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        self._lock = threading.RLock()
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS heartbeat_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    node_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    issued_at INTEGER NOT NULL,
                    nonce TEXT NOT NULL,
                    checkpoint_id TEXT NOT NULL,
                    merkle_root TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    payload_digest TEXT NOT NULL,
                    received_at INTEGER NOT NULL,
                    UNIQUE(node_id, sequence),
                    UNIQUE(node_id, nonce)
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=10, isolation_level="IMMEDIATE")
        db.row_factory = sqlite3.Row
        return db

    def record(self, payload: Mapping[str, Any], *, received_at: int | None = None) -> dict[str, Any]:
        required = ("node_id", "sequence", "issued_at", "nonce", "checkpoint_id", "merkle_root")
        if any(field not in payload for field in required):
            raise MeshIdentityError("malformed-heartbeat-payload")
        node_id, sequence, nonce = payload["node_id"], payload["sequence"], payload["nonce"]
        if not isinstance(node_id, str) or not node_id:
            raise MeshIdentityError("invalid-node-id")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
            raise MeshIdentityError("invalid-sequence")
        if not isinstance(nonce, str) or not nonce:
            raise MeshIdentityError("invalid-nonce")
        encoded = json.dumps(dict(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        with self._lock, self._connect() as db:
            latest = db.execute(
                "SELECT MAX(sequence) AS sequence FROM heartbeat_events WHERE node_id=?",
                (node_id,),
            ).fetchone()["sequence"]
            if latest is not None and sequence <= latest:
                raise MeshIdentityError("durable-non-monotonic-sequence")
            try:
                db.execute(
                    """INSERT INTO heartbeat_events
                    (node_id, sequence, issued_at, nonce, checkpoint_id, merkle_root,
                     payload_json, payload_digest, received_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (node_id, sequence, payload["issued_at"], nonce, payload["checkpoint_id"],
                     payload["merkle_root"], encoded, digest,
                     int(time.time() if received_at is None else received_at)),
                )
            except sqlite3.IntegrityError as exc:
                raise MeshIdentityError("durable-replay-detected") from exc
        return {"node_id": node_id, "sequence": sequence, "payload_digest": digest, "persisted": True}

    def latest(self, node_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM heartbeat_events WHERE node_id=? ORDER BY sequence DESC LIMIT 1",
                (node_id,),
            ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["payload"] = json.loads(result.pop("payload_json"))
        return result

    def verify_chain(self, node_id: str) -> dict[str, Any]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT sequence, payload_json, payload_digest FROM heartbeat_events "
                "WHERE node_id=? ORDER BY sequence ASC", (node_id,)
            ).fetchall()
        previous = 0
        for row in rows:
            payload = json.loads(row["payload_json"])
            digest = hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
            ).hexdigest()
            if row["sequence"] <= previous or digest != row["payload_digest"]:
                return {"valid": False, "events": len(rows), "failed_sequence": row["sequence"]}
            previous = row["sequence"]
        return {"valid": True, "events": len(rows), "last_sequence": previous}


class FederationReceiver:
    """Validates node signatures and freshness before durable append."""

    def __init__(self, registry: NodeRegistry, store: DurableHeartbeatStore,
                 *, max_age_seconds: int = 90, max_clock_skew_seconds: int = 30) -> None:
        self.registry = registry
        self.store = store
        self.max_age_seconds = max_age_seconds
        self.max_clock_skew_seconds = max_clock_skew_seconds

    def ingest(self, envelope: Mapping[str, Any], *, now: int | None = None) -> dict[str, Any]:
        try:
            payload = envelope["payload"]
            signature = envelope["signature"]
            node_id = payload["node_id"]
            issued_at = payload["issued_at"]
        except (KeyError, TypeError):
            raise MeshIdentityError("malformed-heartbeat")
        identity = self.registry.get(node_id) if isinstance(node_id, str) else None
        if identity is None:
            raise MeshIdentityError("unknown-node")
        if not identity.enabled:
            raise MeshIdentityError("node-disabled")
        if isinstance(issued_at, bool) or not isinstance(issued_at, int):
            raise MeshIdentityError("invalid-issued-at")
        if not isinstance(signature, str) or not hmac.compare_digest(signature, _mac(payload, identity.key)):
            raise MeshIdentityError("bad-heartbeat-signature")
        current = int(time.time() if now is None else now)
        age = current - issued_at
        if age > self.max_age_seconds or age < -self.max_clock_skew_seconds:
            raise MeshIdentityError("heartbeat-outside-time-window")
        result = self.store.record(payload, received_at=current)
        return {"status": "accepted", **result}


def make_tls_server(receiver: FederationReceiver, host: str, port: int,
                    certfile: str, keyfile: str) -> ThreadingHTTPServer:
    """Build, but do not start, a TLS-only bounded POST receiver."""
    if not certfile or not keyfile or not Path(certfile).is_file() or not Path(keyfile).is_file():
        raise ValueError("TLS certificate and private key files are required")
    class Handler(BaseHTTPRequestHandler):
        server_version = "EvolutionMeshFederation/6"
        def do_POST(self) -> None:
            if self.path != "/v1/heartbeat":
                self.send_error(404)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length < 1 or length > 16384:
                    self.send_error(413)
                    return
                body = self.rfile.read(length)
                envelope = json.loads(body.decode("utf-8"))
                result = receiver.ingest(envelope)
                response = json.dumps(result, sort_keys=True).encode("utf-8")
                self.send_response(202)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(response)))
                self.end_headers()
                self.wfile.write(response)
            except (ValueError, UnicodeDecodeError, json.JSONDecodeError, MeshIdentityError):
                self.send_error(400, "heartbeat rejected")
        def log_message(self, format: str, *args: Any) -> None:
            return
    server = ThreadingHTTPServer((host, port), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile, keyfile)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    return server


def main() -> int:
    """No implicit listener startup: operators must explicitly provision TLS and call."""
    if os.environ.get("EVOLUTION_MESH_FEDERATION_ENABLED") == "1":
        raise SystemExit("Federation listener requires an explicitly configured application entrypoint.")
    print("Generation 6 durable federation adapter is installed; network listener is disabled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
