"""Tests for the dynasty leaderboard module."""

import hashlib
import json
import unittest

from dynasty_leaderboard import (
    DynastyEntry,
    DynastyLeaderboard,
    LeaderboardVerifier,
)


def _entry(key, stability, drift, terms, multiplier, cert_hash="abc123"):
    return DynastyEntry(
        governance_key=key,
        stability_score=stability,
        net_drift=drift,
        term_count=terms,
        trust_multiplier=multiplier,
        certified_at="2026-12-04T12:00:00+00:00",
        certification_hash=cert_hash,
    )


class TestDynastyLeaderboard(unittest.TestCase):

    def test_stable_dynasty_ranks_above_volatile(self):
        board = DynastyLeaderboard()
        board.add(_entry("dyn-a", 0.95, 0.02, 8, 1.5))
        board.add(_entry("dyn-b", 0.60, 0.30, 6, 1.2))
        rows = board.rank()
        self.assertEqual(rows[0].entry.governance_key, "dyn-a")
        self.assertGreater(rows[0].composite_score, rows[1].composite_score)

    def test_identical_scores_break_on_multiplier(self):
        board = DynastyLeaderboard()
        board.add(_entry("dyn-a", 0.80, 0.05, 5, 1.1))
        board.add(_entry("dyn-b", 0.80, 0.05, 5, 2.0))
        rows = board.rank()
        self.assertEqual(rows[0].entry.governance_key, "dyn-b")

    def test_tampered_seal_rejected(self):
        board = DynastyLeaderboard()
        board.add(_entry("dyn-a", 0.90, 0.01, 7, 1.8))
        seal = board.seal()
        entries = list(board._entries)
        entries[0] = _entry("dyn-a", 0.10, 0.50, 7, 1.8)  # tamper stability
        self.assertFalse(LeaderboardVerifier.verify(entries, seal))

    def test_deterministic_seal(self):
        b1, b2 = DynastyLeaderboard(), DynastyLeaderboard()
        for b in (b1, b2):
            b.add(_entry("dyn-a", 0.88, 0.03, 9, 1.6))
            b.add(_entry("dyn-b", 0.70, 0.15, 5, 1.3))
        self.assertEqual(b1.seal().payload_hash, b2.seal().payload_hash)

    def test_empty_board_returns_no_rows(self):
        board = DynastyLeaderboard()
        self.assertEqual(board.rank(), [])
        seal = board.seal()
        self.assertEqual(seal.row_count, 0)
        self.assertIsNone(seal.top_governance_key)

    def test_markdown_render_contains_rankings(self):
        board = DynastyLeaderboard()
        board.add(_entry("dyn-a", 0.92, 0.02, 8, 1.7))
        md = board.render_markdown()
        self.assertIn("Dynasty Leaderboard", md)
        self.assertIn("dyn-a", md)
        self.assertIn("Seal", md)

    def test_below_five_terms_rejected(self):
        board = DynastyLeaderboard()
        with self.assertRaises(ValueError):
            board.add(_entry("dyn-x", 0.90, 0.02, 4, 1.5))

    def test_verifier_round_trip(self):
        board = DynastyLeaderboard()
        board.add(_entry("dyn-a", 0.91, 0.04, 6, 1.4))
        board.add(_entry("dyn-b", 0.75, 0.12, 10, 1.9))
        seal = board.seal()
        self.assertTrue(LeaderboardVerifier.verify(list(board._entries), seal))


if __name__ == "__main__":
    unittest.main()
