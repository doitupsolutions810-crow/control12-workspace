"""Tests for the fitness commons."""

import time
import unittest

from cross_mesh_fitness_exchange import CrossMeshFitnessExchange, ForeignFitnessRanking
from fitness_commons import CommonsVerifier, FitnessCommons


class TestFitnessCommons(unittest.TestCase):
    def setUp(self):
        self.commons = FitnessCommons()
        ex_a = CrossMeshFitnessExchange({"forecast_engine": 0.9, "courier_election": 0.7})
        ex_a.import_ranking(ForeignFitnessRanking(
            source_mesh_id="mesh-a", bridge_id="b1",
            rankings={"stale_module": 0.85, "forecast_engine": 0.88},
            ratification_age_days=2.0,
        ))
        ex_b = CrossMeshFitnessExchange({"courier_election": 0.6, "new_module": 0.75})
        ex_b.import_ranking(ForeignFitnessRanking(
            source_mesh_id="mesh-b", bridge_id="b2",
            rankings={"forecast_engine": 0.5, "new_module": 0.9},
            ratification_age_days=10.0,
        ))
        self.commons.ingest_exchange("mesh-a", ex_a)
        self.commons.ingest_exchange("mesh-b", ex_b)

    def test_pooled_score_averages_contributors(self):
        entry = self.commons.query("forecast_engine")
        self.assertIsNotNone(entry)
        self.assertEqual(entry.contributor_count, 2)
        self.assertGreater(entry.pooled_score, 0.6)
        self.assertLess(entry.pooled_score, 0.9)

    def test_top_modules_ranks_by_pooled_score(self):
        top = self.commons.top_modules(2)
        self.assertEqual(len(top), 2)
        self.assertGreaterEqual(top[0].pooled_score, top[1].pooled_score)

    def test_contested_module_detected(self):
        # forecast_engine: mesh-a says 0.88, mesh-b says 0.5 — disagreement
        contested = self.commons.contested_modules(threshold=0.5)
        names = [e.module_name for e in contested]
        self.assertIn("forecast_engine", names)

    def test_seal_is_deterministic(self):
        s1 = self.commons.seal()
        s2 = self.commons.seal()
        self.assertEqual(s1, s2)
        self.assertEqual(len(s1), 64)

    def test_verifier_accepts_valid_seal(self):
        seal = self.commons.seal()
        self.assertTrue(CommonsVerifier.verify(self.commons, seal))

    def test_verifier_rejects_tampered_seal(self):
        self.assertFalse(CommonsVerifier.verify(self.commons, "f" * 64))

    def test_query_missing_module_returns_none(self):
        self.assertIsNone(self.commons.query("does_not_exist"))


if __name__ == "__main__":
    unittest.main()
