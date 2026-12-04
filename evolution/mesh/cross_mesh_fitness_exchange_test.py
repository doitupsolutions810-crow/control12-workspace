"""Tests for cross-mesh fitness exchange."""

import time
import unittest

from cross_mesh_fitness_exchange import (
    CrossMeshFitnessExchange,
    FitnessExchangeVerifier,
    ForeignFitnessRanking,
)


class TestCrossMeshFitnessExchange(unittest.TestCase):
    def setUp(self):
        self.native = {"forecast_engine": 0.9, "courier_election": 0.7, "stale_module": 0.2}
        self.exchange = CrossMeshFitnessExchange(self.native)

    def test_fresh_bridge_outranks_stale_native(self):
        foreign = ForeignFitnessRanking(
            source_mesh_id="mesh-b",
            bridge_id="bridge-1",
            rankings={"stale_module": 0.95, "new_module": 0.85},
            ratification_age_days=1.0,
        )
        self.exchange.import_ranking(foreign)
        ranked = self.exchange.rank_modules()
        names = [e.module_name for e in ranked]
        self.assertEqual(names[0], "forecast_engine")
        stale = next(e for e in ranked if e.module_name == "stale_module")
        self.assertGreater(stale.blended_score, 0.2)
        self.assertIn("mesh-b", stale.sources)

    def test_stale_bridge_decays_influence(self):
        fresh = ForeignFitnessRanking(
            source_mesh_id="mesh-b",
            bridge_id="bridge-1",
            rankings={"courier_election": 0.99},
            ratification_age_days=1.0,
        )
        stale = ForeignFitnessRanking(
            source_mesh_id="mesh-c",
            bridge_id="bridge-2",
            rankings={"courier_election": 0.1},
            ratification_age_days=90.0,
        )
        ex = CrossMeshFitnessExchange(self.native)
        ex.import_ranking(fresh)
        ex.import_ranking(stale)
        ev = ex.blended_score("courier_election")
        self.assertGreater(ev.blended_score, 0.7)
        self.assertAlmostEqual(ev.foreign_weight, 1.0 + 0.5 ** 3, places=5)

    def test_seal_is_deterministic(self):
        foreign = ForeignFitnessRanking(
            source_mesh_id="mesh-b",
            bridge_id="bridge-1",
            rankings={"forecast_engine": 0.88},
            ratification_age_days=5.0,
        )
        self.exchange.import_ranking(foreign)
        s1 = self.exchange.seal()
        s2 = self.exchange.seal()
        self.assertEqual(s1, s2)
        self.assertEqual(len(s1), 64)

    def test_verifier_accepts_valid_seal(self):
        foreign = ForeignFitnessRanking(
            source_mesh_id="mesh-b",
            bridge_id="bridge-1",
            rankings={"new_module": 0.9},
            ratification_age_days=2.0,
        )
        self.exchange.import_ranking(foreign)
        seal = self.exchange.seal()
        self.assertTrue(FitnessExchangeVerifier.verify(self.exchange, seal))

    def test_verifier_rejects_tampered_seal(self):
        foreign = ForeignFitnessRanking(
            source_mesh_id="mesh-b",
            bridge_id="bridge-1",
            rankings={"new_module": 0.9},
            ratification_age_days=2.0,
        )
        self.exchange.import_ranking(foreign)
        self.assertFalse(FitnessExchangeVerifier.verify(self.exchange, "0" * 64))

    def test_empty_foreign_falls_back_to_native(self):
        ranked = self.exchange.rank_modules()
        self.assertEqual(ranked[0].module_name, "forecast_engine")
        self.assertEqual(ranked[0].blended_score, 0.9)
        self.assertEqual(ranked[-1].module_name, "stale_module")


if __name__ == "__main__":
    unittest.main()
