"""Tests for fork_threshold_comparison.py"""

import hashlib
import json
import unittest

from fork_threshold_comparison import (
    BandDivergence,
    ForkComparisonVerifier,
    ForkThresholdComparison,
    ThresholdBand,
)


class TestForkThresholdComparison(unittest.TestCase):

    def _band(self, gen, lo, hi, entries=5):
        src = json.dumps({"gen": gen, "lo": lo, "hi": hi}, sort_keys=True)
        return ThresholdBand(gen, lo, hi, entries, hashlib.sha256(src.encode()).hexdigest())

    def test_identical_bands_zero_divergence(self):
        a = self._band("g1", 0.3, 0.7)
        d = self._band("g2", 0.3, 0.7)
        div = ForkThresholdComparison(a, d).compare()
        self.assertEqual(div.divergence_score, 0.0)
        self.assertEqual(div.ancestor_only, [])
        self.assertEqual(div.descendant_only, [])

    def test_descendant_tightened_band(self):
        a = self._band("g1", 0.2, 0.8)
        d = self._band("g2", 0.4, 0.6)
        div = ForkThresholdComparison(a, d).compare()
        self.assertGreater(div.divergence_score, 0.0)
        self.assertTrue(len(div.ancestor_only) > 0)
        self.assertEqual(div.descendant_only, [])
        self.assertLess(div.overlap_low, div.overlap_high)

    def test_descendant_widened_band(self):
        a = self._band("g1", 0.4, 0.6)
        d = self._band("g2", 0.2, 0.8)
        div = ForkThresholdComparison(a, d).compare()
        self.assertGreater(div.divergence_score, 0.0)
        self.assertTrue(len(div.descendant_only) > 0)

    def test_no_overlap_maximum_divergence(self):
        a = self._band("g1", 0.1, 0.2)
        d = self._band("g2", 0.8, 0.9)
        div = ForkThresholdComparison(a, d).compare()
        self.assertGreater(div.divergence_score, 0.5)

    def test_seal_deterministic(self):
        a = self._band("g1", 0.3, 0.7)
        d = self._band("g2", 0.4, 0.6)
        s1 = ForkThresholdComparison(a, d).seal()
        s2 = ForkThresholdComparison(a, d).seal()
        self.assertEqual(s1, s2)
        self.assertEqual(len(s1), 64)

    def test_verifier_accepts_valid_seal(self):
        a = self._band("g1", 0.3, 0.7)
        d = self._band("g2", 0.4, 0.6)
        seal = ForkThresholdComparison(a, d).seal()
        self.assertTrue(ForkComparisonVerifier.verify(a, d, seal))

    def test_verifier_rejects_tampered_seal(self):
        a = self._band("g1", 0.3, 0.7)
        d = self._band("g2", 0.4, 0.6)
        seal = ForkThresholdComparison(a, d).seal()
        self.assertFalse(ForkComparisonVerifier.verify(a, d, seal + "ff"))

    def test_same_generation_rejected(self):
        a = self._band("g1", 0.3, 0.7)
        with self.assertRaises(ValueError):
            ForkThresholdComparison(a, a)

    def test_divergence_payload_roundtrip(self):
        a = self._band("g1", 0.2, 0.8)
        d = self._band("g2", 0.3, 0.7)
        div = ForkThresholdComparison(a, d).compare()
        payload = div.seal_payload()
        self.assertIn("ancestor", payload)
        self.assertIn("descendant", payload)
        self.assertIn("divergence_score", payload)
        self.assertIsInstance(payload["divergence_score"], float)


if __name__ == "__main__":
    unittest.main()
