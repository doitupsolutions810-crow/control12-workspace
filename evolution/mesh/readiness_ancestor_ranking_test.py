import time
import unittest

from readiness_ancestor_ranking import AncestorRanking, ReadinessRecord


class TestDivergenceWeightedRanking(unittest.TestCase):
    def _record(self, tag, score, sealed_at, divergence=0.0):
        return ReadinessRecord(
            genome_tag=tag,
            readiness_score=score,
            witness_freshness=0.9,
            climate_score=0.8,
            sealed_at=sealed_at,
            divergence_score=divergence,
        )

    def test_identical_band_outranks_drifted_peer(self):
        now = time.time()
        ranking = AncestorRanking()
        ranking.add_record(self._record("gen-a", 0.9, now - 3600, divergence=0.0))
        ranking.add_record(self._record("gen-b", 0.9, now - 3600, divergence=0.8))
        ranked = ranking.rank(now)
        self.assertEqual(ranked[0][0], "gen-a")
        self.assertGreater(ranked[0][1], ranked[1][1])

    def test_divergence_penalty_scales_linearly(self):
        now = time.time()
        ranking = AncestorRanking(divergence_penalty_weight=0.5)
        ranking.add_record(self._record("gen-low", 0.9, now, divergence=0.0))
        ranking.add_record(self._record("gen-mid", 0.9, now, divergence=0.5))
        ranking.add_record(self._record("gen-high", 0.9, now, divergence=1.0))
        ranked = dict(ranking.rank(now))
        # 0.9 * (1 - 0.0*0.5) = 0.9; 0.9 * 0.75 = 0.675; 0.9 * 0.5 = 0.45
        self.assertAlmostEqual(ranked["gen-low"], 0.9, places=5)
        self.assertAlmostEqual(ranked["gen-mid"], 0.675, places=5)
        self.assertAlmostEqual(ranked["gen-high"], 0.45, places=5)

    def test_bonus_still_applies_before_penalty(self):
        now = time.time()
        ranking = AncestorRanking()
        ranking.add_record(self._record("gen-bonus", 0.9, now, divergence=0.0))
        ranking.add_record(self._record("gen-plain", 0.95, now, divergence=0.0))
        ranked = ranking.rank(now)
        # plain 0.95 > bonus 0.9 + 0.1 = 1.0? No: 0.95 < 1.0, so bonus wins
        self.assertEqual(ranked[0][0], "gen-bonus")

    def test_tampered_record_rejected(self):
        rec = self._record("gen-x", 0.8, time.time())
        rec.payload_hash = "deadbeef"
        ranking = AncestorRanking()
        with self.assertRaises(ValueError):
            ranking.add_record(rec)

    def test_preferred_ancestor_is_divergence_aware(self):
        now = time.time()
        ranking = AncestorRanking()
        ranking.add_record(self._record("gen-drifted", 0.95, now, divergence=0.9))
        ranking.add_record(self._record("gen-clean", 0.8, now, divergence=0.0))
        self.assertEqual(ranking.preferred_ancestor(now), "gen-clean")

    def test_seal_deterministic_across_rebuilds(self):
        now = 1700000000.0
        r1 = AncestorRanking()
        r1.add_record(self._record("gen-1", 0.7, now - 1000, divergence=0.2))
        r1.add_record(self._record("gen-2", 0.6, now - 2000, divergence=0.0))
        r2 = AncestorRanking()
        r2.add_record(self._record("gen-2", 0.6, now - 2000, divergence=0.0))
        r2.add_record(self._record("gen-1", 0.7, now - 1000, divergence=0.2))
        self.assertEqual(r1.seal_ranking(now), r2.seal_ranking(now))


if __name__ == "__main__":
    unittest.main()
