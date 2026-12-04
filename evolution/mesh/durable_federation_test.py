import tempfile
import unittest
from pathlib import Path

from durable_federation import DurableHeartbeatStore, FederationReceiver
from node_identity import HeartbeatAgent, MeshIdentityError, NodeRegistry

KEY = "a" * 48
ROOT = "f" * 64


class DurableFederationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.temp.name) / "ledger.sqlite3")
        self.store = DurableHeartbeatStore(self.db)
        self.registry = NodeRegistry()
        self.registry.enroll("node-a", KEY, approved=True, now=1000)
        self.agent = HeartbeatAgent("node-a", KEY)
        self.receiver = FederationReceiver(self.registry, self.store)

    def tearDown(self):
        self.temp.cleanup()

    def test_signed_heartbeat_is_persisted(self):
        beat = self.agent.emit("checkpoint-1", ROOT, now=1010, nonce="1" * 32)
        result = self.receiver.ingest(beat, now=1011)
        self.assertTrue(result["persisted"])
        self.assertEqual(self.store.latest("node-a")["sequence"], 1)

    def test_replay_is_rejected_after_store_reopen(self):
        beat = self.agent.emit("checkpoint-1", ROOT, now=1010, nonce="2" * 32)
        self.receiver.ingest(beat, now=1010)
        reopened = DurableHeartbeatStore(self.db)
        with self.assertRaisesRegex(MeshIdentityError, "durable-non-monotonic"):
            FederationReceiver(self.registry, reopened).ingest(beat, now=1011)

    def test_out_of_order_sequence_rejected(self):
        first = self.agent.emit("checkpoint-1", ROOT, now=1010, nonce="3" * 32)
        second = self.agent.emit("checkpoint-1", ROOT, now=1011, nonce="4" * 32)
        self.receiver.ingest(second, now=1011)
        with self.assertRaisesRegex(MeshIdentityError, "durable-non-monotonic"):
            self.receiver.ingest(first, now=1011)

    def test_signature_tampering_rejected(self):
        beat = self.agent.emit("checkpoint-1", ROOT, now=1010)
        beat["payload"]["checkpoint_id"] = "forged"
        with self.assertRaisesRegex(MeshIdentityError, "bad-heartbeat-signature"):
            self.receiver.ingest(beat, now=1010)

    def test_disabled_node_rejected(self):
        self.registry.disable("node-a")
        beat = self.agent.emit("checkpoint-1", ROOT, now=1010)
        with self.assertRaisesRegex(MeshIdentityError, "node-disabled"):
            self.receiver.ingest(beat, now=1010)


    def test_future_clock_skew_rejected(self):
        beat = self.agent.emit("checkpoint-1", ROOT, now=1100)
        with self.assertRaisesRegex(MeshIdentityError, "outside-time-window"):
            self.receiver.ingest(beat, now=1000)

    def test_ledger_integrity_verification(self):
        for index in range(1, 4):
            beat = self.agent.emit("checkpoint-1", ROOT, now=1000 + index, nonce=hex(index)[2:] * 32)
            self.receiver.ingest(beat, now=1000 + index)
        self.assertEqual(self.store.verify_chain("node-a")["events"], 3)
        self.assertTrue(self.store.verify_chain("node-a")["valid"])


if __name__ == "__main__":
    unittest.main()
