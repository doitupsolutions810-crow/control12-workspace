import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from asymmetric_identity import (
    AsymmetricFederationReceiver, AsymmetricNodeRegistry, Ed25519HeartbeatAgent,
    key_fingerprint, public_key_pem,
)
from durable_federation import DurableHeartbeatStore
from node_identity import MeshIdentityError

ROOT = "e" * 64


class AsymmetricIdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = DurableHeartbeatStore(str(Path(self.temp.name) / "ledger.sqlite3"))
        self.registry = AsymmetricNodeRegistry()
        self.keys = {name: Ed25519PrivateKey.generate() for name in ("node-a", "node-b")}
        for name, key in self.keys.items():
            self.registry.enroll(name, public_key_pem(key), approved=True, now=1000)
        self.receiver = AsymmetricFederationReceiver(self.registry, self.store)

    def tearDown(self):
        self.temp.cleanup()

    def test_two_distinct_nodes_are_authenticated_and_persisted(self):
        for index, name in enumerate(("node-a", "node-b"), 1):
            agent = Ed25519HeartbeatAgent(name, self.keys[name])
            beat = agent.emit("checkpoint", ROOT, now=1010, nonce=f"{index:032x}")
            self.assertEqual(self.receiver.ingest(beat, now=1011)["status"], "accepted")
        self.assertTrue(self.store.verify_chain("node-a")["valid"])
        self.assertTrue(self.store.verify_chain("node-b")["valid"])

    def test_signature_tampering_rejected(self):
        beat = Ed25519HeartbeatAgent("node-a", self.keys["node-a"]).emit("checkpoint", ROOT, now=1010)
        beat["payload"]["checkpoint_id"] = "forged"
        with self.assertRaisesRegex(MeshIdentityError, "bad-heartbeat-signature"):
            self.receiver.ingest(beat, now=1010)

    def test_key_rotation_revokes_old_signer(self):
        old_agent = Ed25519HeartbeatAgent("node-a", self.keys["node-a"])
        replacement = Ed25519PrivateKey.generate()
        self.registry.rotate("node-a", public_key_pem(replacement), approved=True, now=1020)
        old_beat = old_agent.emit("checkpoint", ROOT, now=1021)
        with self.assertRaisesRegex(MeshIdentityError, "revoked-or-inactive"):
            self.receiver.ingest(old_beat, now=1021)
        new_beat = Ed25519HeartbeatAgent("node-a", replacement).emit("checkpoint", ROOT, now=1021)
        self.assertEqual(self.receiver.ingest(new_beat, now=1021)["status"], "accepted")

    def test_rotation_requires_operator_approval(self):
        with self.assertRaisesRegex(MeshIdentityError, "operator-approval-required"):
            self.registry.rotate("node-a", public_key_pem(Ed25519PrivateKey.generate()))

    def test_disabled_node_cannot_ingest(self):
        self.registry.disable("node-a")
        beat = Ed25519HeartbeatAgent("node-a", self.keys["node-a"]).emit("checkpoint", ROOT, now=1010)
        with self.assertRaisesRegex(MeshIdentityError, "node-disabled"):
            self.receiver.ingest(beat, now=1010)

    def test_wrong_node_key_cannot_impersonate(self):
        beat = Ed25519HeartbeatAgent("node-a", self.keys["node-b"]).emit("checkpoint", ROOT, now=1010)
        with self.assertRaises(MeshIdentityError):
            self.receiver.ingest(beat, now=1010)


if __name__ == "__main__":
    unittest.main()
