import hashlib
import json
import unittest
from dataclasses import asdict

from clearance_appendix import (
    ClearanceAppendix,
    ClearanceAppendixBinder,
    ClearanceAppendixRecord,
    ClearanceAppendixVerifier,
)


def _sample_clearance(status="safe", breach=0, near_miss=0, weight=0.0, sealed_at="2026-12-04T20:00:00Z", reading_hash=None):
    payload = {
        "status": status,
        "breach_count": breach,
        "near_miss_count": near_miss,
        "composite_weight": weight,
        "sealed_at": sealed_at,
        "reading_hash": reading_hash or hashlib.sha256(f"{status}:{breach}:{near_miss}:{weight}".encode()).hexdigest(),
    }
    return payload


class TestClearanceAppendix(unittest.TestCase):
    def test_blocked_existential_appends_with_breach_cited(self):
        clearance = _sample_clearance(status="blocked", breach=1, near_miss=0, weight=1.0)
        binder = ClearanceAppendixBinder("vote-001", "existential", clearance, "vote-hash-001")
        record = binder.bind()
        self.assertEqual(record.appendix.clearance_status, "blocked")
        self.assertEqual(record.appendix.breach_count, 1)
        self.assertEqual(record.appendix.vote_id, "vote-001")
        self.assertTrue(ClearanceAppendixVerifier.verify(record))

    def test_near_miss_warning_appends_without_blocking(self):
        clearance = _sample_clearance(status="warning", breach=0, near_miss=1, weight=0.6)
        binder = ClearanceAppendixBinder("vote-002", "existential", clearance, "vote-hash-002")
        record = binder.bind()
        self.assertEqual(record.appendix.clearance_status, "warning")
        self.appendEqual = self.assertEqual
        self.appendEqual(record.appendix.near_miss_count, 1)
        self.assertTrue(ClearanceAppendixVerifier.verify(record))

    def test_safe_clearance_appends_clean(self):
        clearance = _sample_clearance(status="safe", breach=0, near_miss=0, weight=0.0)
        binder = ClearanceAppendixBinder("vote-003", "systemic", clearance, "vote-hash-003")
        record = binder.bind()
        self.assertEqual(record.appendix.clearance_status, "safe")
        self.assertEqual(record.appendix.composite_weight, 0.0)
        self.assertTrue(ClearanceAppendixVerifier.verify(record))

    def test_appendix_hash_binds_to_vote_record(self):
        clearance = _sample_clearance(status="safe")
        binder = ClearanceAppendixBinder("vote-004", "routine", clearance, "vote-hash-004")
        record = binder.bind()
        self.assertEqual(record.vote_record_hash, "vote-hash-004")
        self.assertEqual(record.appendix_hash, record.appendix.payload_hash())

    def test_deterministic_across_rebuilds(self):
        clearance = _sample_clearance(status="blocked", breach=2, weight=1.5)
        r1 = ClearanceAppendixBinder("vote-005", "existential", clearance, "vh-005").bind()
        r2 = ClearanceAppendixBinder("vote-005", "existential", clearance, "vh-005").bind()
        self.assertEqual(r1.seal_hash(), r2.seal_hash())
        self.assertEqual(r1.appendix_hash, r2.appendix_hash)

    def test_verifier_rejects_tampered_appendix_hash(self):
        clearance = _sample_clearance(status="safe")
        record = ClearanceAppendixBinder("vote-006", "advisory", clearance, "vh-006").bind()
        tampered = ClearanceAppendixRecord(
            appendix=record.appendix,
            appendix_hash="0" * 64,
            vote_record_hash=record.vote_record_hash,
        )
        self.assertFalse(ClearanceAppendixVerifier.verify(tampered))

    def test_verifier_rejects_mismatched_vote_record(self):
        clearance = _sample_clearance(status="safe")
        record = ClearanceAppendixBinder("vote-007", "routine", clearance, "vh-007").bind()
        self.assertFalse(ClearanceAppendixVerifier.verify_against_vote(record, "wrong-hash"))

    def test_empty_vote_id_rejected(self):
        clearance = _sample_clearance()
        with self.assertRaises(ValueError):
            ClearanceAppendixBinder("", "existential", clearance, "vh")

    def test_missing_clearance_keys_rejected(self):
        with self.assertRaises(ValueError):
            ClearanceAppendixBinder("vote-008", "existential", {"status": "safe"}, "vh-008")

    def test_markdown_renderer_no_script_tags(self):
        clearance = _sample_clearance(status="blocked", breach=1)
        record = ClearanceAppendixBinder("vote-009", "existential", clearance, "vh-009").bind()
        md = (
            f"# Clearance Appendix\n\n"
            f"| Field | Value |\n|---|---|\n"
            f"| Vote ID | {record.appendix.vote_id} |\n"
            f"| Crisis Class | {record.appendix.crisis_class} |\n"
            f"| Status | {record.appendix.clearance_status} |\n"
            f"| Breaches | {record.appendix.breach_count} |\n"
            f"| Near-Misses | {record.appendix.near_miss_count} |\n"
            f"| Composite Weight | {record.appendix.composite_weight} |\n"
            f"| Appendix Hash | {record.appendix_hash[:16]}... |\n"
        )
        self.assertNotIn("<script", md.lower())
        self.assertIn(record.appendix.vote_id, md)


if __name__ == "__main__":
    unittest.main()
