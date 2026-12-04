"""Tests for the anchor-hash query interface."""

import hashlib
import json
import unittest

from anchor_hash_query import (
    AnchorHashQuery,
    AnchorNotFound,
    AnchorRecord,
)


def _make_record(suffix: str, status: str = "verified") -> AnchorRecord:
    return AnchorRecord(
        anchor_hash=f"anchor-{suffix}",
        dossier_chain_tip=f"tip-{suffix}",
        preamble_chapter_hash=f"chapter-{suffix}",
        verification_status=status,
        sealed_at=f"2026-12-04T20:00:0{suffix}",
    )


class TestAnchorHashQuery(unittest.TestCase):

    def test_single_query_returns_record(self):
        rec = _make_record("a")
        q = AnchorHashQuery([rec])
        result = q.query("anchor-a")
        self.assertEqual(result.dossier_chain_tip, "tip-a")
        self.assertEqual(result.preamble_chapter_hash, "chapter-a")
        self.assertEqual(result.verification_status, "verified")

    def test_missing_hash_raises_clean_error(self):
        q = AnchorHashQuery([_make_record("a")])
        with self.assertRaises(AnchorNotFound) as ctx:
            q.query("anchor-missing")
        self.assertEqual(ctx.exception.anchor_hash, "anchor-missing")
        self.assertNotIn("Traceback", str(ctx.exception))

    def test_batch_variant_mixed_results(self):
        q = AnchorHashQuery([_make_record("a"), _make_record("b")])
        results = q.query_batch(["anchor-a", "anchor-missing", "anchor-b"])
        self.assertIsNotNone(results["anchor-a"])
        self.assertIsNone(results["anchor-missing"])
        self.assertIsNotNone(results["anchor-b"])
        self.assertEqual(results["anchor-a"].dossier_chain_tip, "tip-a")

    def test_batch_preserves_input_order_in_keys(self):
        q = AnchorHashQuery([_make_record("a")])
        results = q.query_batch(["anchor-missing", "anchor-a", "anchor-other"])
        self.assertEqual(list(results.keys()), ["anchor-missing", "anchor-a", "anchor-other"])

    def test_duplicate_anchor_hash_rejected_at_construction(self):
        with self.assertRaises(ValueError):
            AnchorHashQuery([_make_record("a"), _make_record("a")])

    def test_add_record_duplicate_rejected(self):
        q = AnchorHashQuery([_make_record("a")])
        with self.assertRaises(ValueError):
            q.add_record(_make_record("a"))

    def test_record_hash_deterministic(self):
        r1 = _make_record("a")
        r2 = _make_record("a")
        self.assertEqual(r1.record_hash, r2.record_hash)

    def test_record_hash_differs_on_tamper(self):
        r1 = _make_record("a")
        r2 = AnchorRecord(
            anchor_hash="anchor-a-tampered",
            dossier_chain_tip="tip-a",
            preamble_chapter_hash="chapter-a",
            verification_status="verified",
            sealed_at="2026-12-04T20:00:0a",
        )
        self.assertNotEqual(r1.record_hash, r2.record_hash)

    def test_cache_insertion_order_stable(self):
        q = AnchorHashQuery([_make_record("b"), _make_record("a")])
        seal1 = q.seal()
        seal2 = q.seal()
        self.assertEqual(seal1, seal2)
        self.assertEqual(q.cache_size, 2)

    def test_empty_cache_seal_safe(self):
        q = AnchorHashQuery()
        seal = q.seal()
        self.assertEqual(len(seal), 64)
        self.assertEqual(q.cache_size, 0)

    def test_record_round_trip_as_dict(self):
        rec = _make_record("a")
        d = rec.to_dict()
        restored = AnchorRecord(**d)
        self.assertEqual(rec.anchor_hash, restored.anchor_hash)
        self.assertEqual(rec.record_hash, restored.record_hash)

    def test_query_does_not_mutate_cache(self):
        q = AnchorHashQuery([_make_record("a")])
        before = q.seal()
        q.query("anchor-a")
        self.assertEqual(before, q.seal())


if __name__ == "__main__":
    unittest.main()
