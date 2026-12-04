"""Generation 8 persistence, authorization, audit, and multi-node rehearsal tests."""
from __future__ import annotations

import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from asymmetric_identity import AsymmetricFederationReceiver, Ed25519HeartbeatAgent
from durable_federation import DurableHeartbeatStore
from durable_governance import DurableNodeRegistry
from node_identity import MeshIdentityError


def public_pem(key: Ed25519PrivateKey) -> str:
    from cryptography.hazmat.primitives import serialization
    return key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode("ascii")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="mesh-generation-8-") as directory:
        root = Path(directory)
        registry_db = root / "governance.sqlite"
        heartbeat_db = root / "heartbeats.sqlite"
        audit_key = Ed25519PrivateKey.generate()
        registry = DurableNodeRegistry(registry_db, audit_signer=audit_key)
        store = DurableHeartbeatStore(heartbeat_db)
        receiver = AsymmetricFederationReceiver(registry, store)

        node_keys = {name: Ed25519PrivateKey.generate() for name in ("node-a", "node-b", "node-c")}
        for index, (node_id, key) in enumerate(node_keys.items(), start=1):
            registry.enroll(node_id, public_pem(key), approved=True, actor="steward:test", now=1000 + index)
            agent = Ed25519HeartbeatAgent(node_id, key)
            accepted = receiver.ingest(agent.emit("checkpoint-g8", "a" * 64, now=1010 + index), now=1010 + index)
            assert accepted["status"] == "accepted"

        assert store.verify_chain("node-a")["valid"]
        # Restart both stores and verify durable state survives process reconstruction.
        registry = DurableNodeRegistry(registry_db, audit_signer=audit_key)
        store = DurableHeartbeatStore(heartbeat_db)
        assert registry.get("node-b") is not None
        assert store.latest("node-c")["sequence"] == 1

        replacement = Ed25519PrivateKey.generate()
        old_id = registry.get("node-a").key_id
        registry.rotate("node-a", public_pem(replacement), approved=True, actor="steward:test", now=1100)
        assert registry.key_revoked(old_id)
        assert registry.verify_audit()["valid"]
        try:
            receiver = AsymmetricFederationReceiver(registry, store)
            receiver.ingest(Ed25519HeartbeatAgent("node-a", node_keys["node-a"]).emit(
                "checkpoint-g8", "a" * 64, now=1101), now=1101)
        except MeshIdentityError as error:
            assert str(error) == "node-key-revoked-or-inactive"
        else:
            raise AssertionError("revoked key was accepted")

        registry.disable("node-b", actor="steward:test", now=1102)
        assert registry.get("node-b").enabled is False
        assert registry.verify_audit() == {
            "valid": True, "events": 5, "head": registry.verify_audit()["head"]
        }
        try:
            receiver = AsymmetricFederationReceiver(registry, store)
            receiver.ingest(Ed25519HeartbeatAgent("node-b", node_keys["node-b"]).emit(
                "checkpoint-g8", "a" * 64, now=1103), now=1103)
        except MeshIdentityError as error:
            assert str(error) == "node-disabled"
        else:
            raise AssertionError("disabled node was accepted")

        # Tamper with a persisted audit record and prove verification fails closed.
        import sqlite3
        with sqlite3.connect(registry_db) as db:
            db.execute("UPDATE governance_audit SET action='tampered' WHERE event_id=1")
        assert registry.verify_audit()["valid"] is False
    print("Generation 8 durable governance tests passed.")


if __name__ == "__main__":
    main()
