import unittest

from node_identity import (
    HeartbeatAgent,
    HeartbeatMonitor,
    MeshIdentityError,
    NodeRegistry,
    RecoveryApprovalGate,
)

KEY_A = "a" * 48
KEY_B = "b" * 48
KEY_C = "c" * 48
ROOT = "f" * 64


class NodeIdentityTests(unittest.TestCase):
    def setUp(self):
        self.registry = NodeRegistry()
        self.registry.enroll("node-a", KEY_A, approved=True, now=1000)
        self.agent = HeartbeatAgent("node-a", KEY_A)
        self.monitor = HeartbeatMonitor(self.registry, max_age_seconds=90)

    def test_valid_heartbeat_and_alive_status(self):
        beat = self.agent.emit("checkpoint-1", ROOT, now=1010, nonce="1" * 32)
        self.assertEqual(self.monitor.ingest(beat, now=1011)["status"], "alive")
        self.assertEqual(self.monitor.status("node-a", now=1012)["status"], "alive")

    def test_replay_rejected(self):
        beat = self.agent.emit("checkpoint-1", ROOT, now=1010, nonce="2" * 32)
        self.monitor.ingest(beat, now=1010)
        with self.assertRaisesRegex(MeshIdentityError, "non-monotonic-sequence|replayed-heartbeat"):
            self.monitor.ingest(beat, now=1010)

    def test_tampering_rejected(self):
        beat = self.agent.emit("checkpoint-1", ROOT, now=1010)
        beat["payload"]["merkle_root"] = "e" * 64
        with self.assertRaisesRegex(MeshIdentityError, "bad-heartbeat-signature"):
            self.monitor.ingest(beat, now=1010)

    def test_stale_node_is_offline_and_never_repairable(self):
        beat = self.agent.emit("checkpoint-1", ROOT, now=1010)
        self.monitor.ingest(beat, now=1010)
        result = self.monitor.status("node-a", now=1200)
        self.assertEqual(result["status"], "offline")
        self.assertFalse(result["repair_allowed"])

    def test_enrollment_requires_operator_approval(self):
        with self.assertRaisesRegex(MeshIdentityError, "operator-approval-required"):
            self.registry.enroll("node-b", KEY_B)

    def test_disabled_node_rejected(self):
        self.registry.disable("node-a")
        beat = self.agent.emit("checkpoint-1", ROOT, now=1010)
        with self.assertRaisesRegex(MeshIdentityError, "node-disabled"):
            self.monitor.ingest(beat, now=1010)

    def test_clock_skew_rejected(self):
        beat = self.agent.emit("checkpoint-1", ROOT, now=500)
        with self.assertRaisesRegex(MeshIdentityError, "outside-time-window"):
            self.monitor.ingest(beat, now=1000)


class RecoveryApprovalTests(unittest.TestCase):
    def setUp(self):
        self.gate = RecoveryApprovalGate(
            {"steward-a": KEY_A, "steward-b": KEY_B, "steward-c": KEY_C},
            threshold=2,
        )
        self.plan = {
            "plan_id": "plan-123",
            "node_id": "node-a",
            "checkpoint_id": "checkpoint-9",
            "expires_at": 2000,
        }

    def test_two_distinct_stewards_authorize_intent_only(self):
        approvals = [
            self.gate.sign("steward-a", self.plan),
            self.gate.sign("steward-b", self.plan),
        ]
        result = self.gate.authorize(self.plan, approvals, now=1500)
        self.assertTrue(result["authorized"])
        self.assertEqual(result["execution"], "not-performed")
        self.assertEqual(result["scope"], "authorization-only")

    def test_duplicate_approval_does_not_meet_threshold(self):
        approval = self.gate.sign("steward-a", self.plan)
        with self.assertRaisesRegex(MeshIdentityError, "insufficient-distinct"):
            self.gate.authorize(self.plan, [approval, approval], now=1500)

    def test_plan_tampering_invalidates_approval(self):
        approval = self.gate.sign("steward-a", self.plan)
        changed = dict(self.plan, node_id="node-b")
        with self.assertRaisesRegex(MeshIdentityError, "insufficient-distinct"):
            self.gate.authorize(changed, [approval], now=1500)

    def test_expired_plan_rejected(self):
        approvals = [self.gate.sign("steward-a", self.plan), self.gate.sign("steward-b", self.plan)]
        with self.assertRaisesRegex(MeshIdentityError, "expired"):
            self.gate.authorize(self.plan, approvals, now=2000)


if __name__ == "__main__":
    unittest.main()
