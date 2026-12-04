"""Tests for cornered-vote discount."""

import hashlib
import json
import unittest

from cornered_vote_discount import (
    CorneredVoteDiscount,
    CorneredVoteDiscountComputer,
    CorneredVoteDiscountMarkdownRenderer,
    CorneredVoteDiscountVerifier,
    LineageVoteProfile,
    RatificationPrecedent,
    VoteClassification,
)


def _precedent(tag: str, clause: str, breach: bool, classification: VoteClassification) -> RatificationPrecedent:
    return RatificationPrecedent(
        ratification_record_hash=f"rec-{tag}",
        clause_id=clause,
        erosion_signal_hash=f"eros-{tag}",
        active_breach=breach,
        classification=classification,
    )


class TestCorneredVoteDiscount(unittest.TestCase):

    def setUp(self):
        self.computer = CorneredVoteDiscountComputer()
        self.verifier = CorneredVoteDiscountVerifier(self.computer)
        self.renderer = CorneredVoteDiscountMarkdownRenderer()

    def test_all_willing_zero_discount(self):
        profile = LineageVoteProfile(
            lineage_id="mesh-alpha",
            precedents=(
                _precedent("1", "clause-a", False, VoteClassification.WILLING),
                _precedent("2", "clause-b", False, VoteClassification.WILLING),
            ),
        )
        reading = self.computer.compute(profile)
        self.assertEqual(reading.cornered_count, 0)
        self.assertEqual(reading.discount, 0.0)
        self.assertTrue(self.verifier.verify(profile, reading))

    def test_all_cornered_full_discount(self):
        profile = LineageVoteProfile(
            lineage_id="mesh-beta",
            precedents=(
                _precedent("1", "clause-a", True, VoteClassification.CORNERED),
                _precedent("2", "clause-b", True, VoteClassification.CORNERED),
                _precedent("3", "clause-c", True, VoteClassification.CORNERED),
            ),
        )
        reading = self.computer.compute(profile)
        self.assertEqual(reading.cornered_count, 3)
        self.assertAlmostEqual(reading.cornered_ratio, 1.0)
        self.assertAlmostEqual(reading.discount, 0.6)
        self.assertTrue(self.verifier.verify(profile, reading))

    def test_mixed_ratio(self):
        profile = LineageVoteProfile(
            lineage_id="mesh-gamma",
            precedents=(
                _precedent("1", "clause-a", True, VoteClassification.CORNERED),
                _precedent("2", "clause-b", False, VoteClassification.WILLING),
                _precedent("3", "clause-c", False, VoteClassification.WILLING),
                _precedent("4", "clause-d", False, VoteClassification.WILLING),
            ),
        )
        reading = self.computer.compute(profile)
        self.assertEqual(reading.cornered_count, 1)
        self.assertAlmostEqual(reading.cornered_ratio, 0.25)
        self.assertAlmostEqual(reading.discount, 0.15)
        self.assertTrue(self.verifier.verify(profile, reading))

    def test_deterministic_seal(self):
        profile = LineageVoteProfile(
            lineage_id="mesh-delta",
            precedents=(
                _precedent("1", "clause-a", True, VoteClassification.CORNERED),
                _precedent("2", "clause-b", False, VoteClassification.WILLING),
            ),
        )
        r1 = self.computer.compute(profile)
        r2 = self.computer.compute(profile)
        self.assertEqual(r1.reading_hash, r2.reading_hash)

    def test_tamper_rejection(self):
        profile = LineageVoteProfile(
            lineage_id="mesh-eps",
            precedents=(
                _precedent("1", "clause-a", False, VoteClassification.WILLING),
            ),
        )
        reading = self.computer.compute(profile)
        tampered = CorneredVoteDiscount(
            lineage_id=reading.lineage_id,
            total_precedents=reading.total_precedents,
            cornered_count=reading.cornered_count,
            willing_count=reading.willing_count,
            cornered_ratio=reading.cornered_ratio,
            discount=0.99,
            reading_hash=reading.reading_hash,
        )
        self.assertFalse(self.verifier.verify(profile, tampered))

    def test_empty_lineage_rejected(self):
        with self.assertRaises(ValueError):
            LineageVoteProfile(lineage_id="mesh-zeta", precedents=())

    def test_duplicate_precedent_rejected(self):
        with self.assertRaises(ValueError):
            LineageVoteProfile(
                lineage_id="mesh-eta",
                precedents=(
                    _precedent("1", "clause-a", False, VoteClassification.WILLING),
                    _precedent("1", "clause-b", True, VoteClassification.CORNERED),
                ),
            )

    def test_markdown_no_scripts(self):
        profile = LineageVoteProfile(
            lineage_id="mesh-theta",
            precedents=(
                _precedent("1", "clause-a", True, VoteClassification.CORNERED),
            ),
        )
        reading = self.computer.compute(profile)
        md = self.renderer.render(reading)
        self.assertNotIn("<script", md.lower())
        self.assertIn("mesh-theta", md)
        self.assertIn("Cornered", md)


if __name__ == "__main__":
    unittest.main()
