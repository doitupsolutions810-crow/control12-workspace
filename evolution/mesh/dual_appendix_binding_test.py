import hashlib
import json
import unittest

from dual_appendix_binding import (
    ClearanceAppendixInput,
    GapEscalationInput,
    DualAppendixBinder,
    DualAppendixVerifier,
    DualAppendixMarkdownRenderer,
)


class TestDualAppendixBinding(unittest.TestCase):
    def setUp(self):
        self.binder = DualAppendixBinder()
        self.verifier = DualAppendixVerifier()
        self.renderer = DualAppendixMarkdownRenderer()
        self.clearance = ClearanceAppendixInput(
            vote_record_hash="vote-001",
            clearance_hash="clear-001",
            status="safe",
            breach_count=0,
            near_miss_count=1,
            composite_weight=0.15,
        )
        self.gap = GapEscalationInput(
            applicant_id="vote-001",
            escalation_active=True,
            gap_mesh_count=3,
            threshold=2,
        )

    def test_blocked_existential_binds_both(self):
        clearance = ClearanceAppendixInput(
            vote_record_hash="vote-002", clearance_hash="clear-002", status="blocked",
            breach_count=2, near_miss_count=0, composite_weight=0.8,
        )
        gap = GapEscalationInput("vote-002", True, 4, 2)
        record = self.binder.bind(clearance, gap)
        self.assertEqual(record.appendix.clearance_status, "blocked")
        self.assertTrue(record.appendix.escalation_active)
        self.assertEqual(record.appendix.gap_mesh_count, 4)

    def test_near_miss_warning_binds(self):
        record = self.binder.bind(self.clearance, self.gap)
        self.assertEqual(record.appendix.clearance_status, "safe")
        self.assertTrue(record.appendix.escalation_active)

    def test_safe_clearance_no_escalation(self):
        gap = GapEscalationInput("vote-001", False, 1, 2)
        record = self.binder.bind(self.clearance, gap)
        self.assertFalse(record.appendix.escalation_active)
        self.assertEqual(record.appendix.gap_mesh_count, 1)

    def test_hash_binds_to_vote_record(self):
        record = self.binder.bind(self.clearance, self.gap)
        self.assertEqual(record.appendix.vote_record_hash, "vote-001")
        self.assertIn(record.appendix.vote_record_hash, record.appendix.to_dict().values())

    def test_deterministic_across_rebuilds(self):
        r1 = self.binder.bind(self.clearance, self.gap)
        r2 = self.binder.bind(self.clearance, self.gap)
        self.assertEqual(r1.record_hash, r2.record_hash)
        self.assertEqual(r1.appendix.appendix_hash, r2.appendix.appendix_hash)

    def test_tampered_appendix_hash_rejects(self):
        record = self.binder.bind(self.clearance, self.gap)
        record.appendix.appendix_hash = "0" * 64
        self.assertFalse(self.verifier.verify(record))

    def test_mismatched_vote_record_rejects(self):
        clearance = ClearanceAppendixInput(
            vote_record_hash="vote-AAA", clearance_hash="clear-001", status="safe",
            breach_count=0, near_miss_count=0, composite_weight=0.0,
        )
        with self.assertRaises(Exception):
            self.binder.bind(clearance, self.gap)

    def test_empty_vote_id_rejects(self):
        with self.assertRaises(ValueError):
            ClearanceAppendixInput("", "clear-001", "safe", 0, 0, 0.0)

    def test_missing_clearance_key_rejects(self):
        with self.assertRaises(ValueError):
            ClearanceAppendixInput("vote-001", "", "safe", 0, 0, 0.0)

    def test_markdown_no_script_tags(self):
        record = self.binder.bind(self.clearance, self.gap)
        md = self.renderer.render(record)
        self.assertNotIn("<script", md)
        self.assertIn("Dual Appendix Binding", md)
        self.assertIn("vote-001", md)

    def test_dict_round_trip(self):
        record = self.binder.bind(self.clearance, self.gap)
        d = record.to_dict()
        self.assertIn("appendix", d)
        self.assertIn("record_hash", d)
        self.assertEqual(d["record_hash"], record.record_hash)


if __name__ == "__main__":
    unittest.main()
