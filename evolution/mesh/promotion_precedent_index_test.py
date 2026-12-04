import hashlib
import json
import unittest

from promotion_precedent_index import (
    PrecedentIndexVerifier,
    PrecedentQuery,
    PromotionPrecedent,
    PromotionPrecedentIndex,
)


def make_precedent(node_id, probation_score, fitness, witness, climate, outcome, term_days=30):
    p = PromotionPrecedent(
        node_id=node_id,
        probation_score=probation_score,
        fitness_contribution=fitness,
        witness_compliance=witness,
        climate_alignment=climate,
        outcome=outcome,
        seal_hash="",  # placeholder
        term_days=term_days,
    )
    p.seal_hash = p.payload_hash()
    return p


class TestPromotionPrecedentIndex(unittest.TestCase):
    def test_clean_index_and_query(self):
        idx = PromotionPrecedentIndex()
        p1 = make_precedent("node-a", 0.92, 0.88, 1.0, 0.95, "promoted")
        p2 = make_precedent("node-b", 0.71, 0.60, 0.9, 0.80, "extended")
        idx.add(p1)
        idx.add(p2)
        results = idx.query(PrecedentQuery(min_probation_score=0.85))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].node_id, "node-a")

    def test_outcome_filter(self):
        idx = PromotionPrecedentIndex()
        idx.add(make_precedent("node-a", 0.92, 0.88, 1.0, 0.95, "promoted"))
        idx.add(make_precedent("node-b", 0.40, 0.30, 0.5, 0.40, "rejected"))
        idx.add(make_precedent("node-c", 0.75, 0.70, 0.8, 0.75, "extended"))
        rejected = idx.query(PrecedentQuery(outcome="rejected"))
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0].node_id, "node-b")

    def test_tampered_seal_rejected(self):
        p = make_precedent("node-a", 0.92, 0.88, 1.0, 0.95, "promoted")
        p.seal_hash = "0" * 64  # tampered
        idx = PromotionPrecedentIndex()
        with self.assertRaises(ValueError):
            idx.add(p)

    def test_pattern_summary(self):
        idx = PromotionPrecedentIndex()
        idx.add(make_precedent("node-a", 0.92, 0.88, 1.0, 0.95, "promoted"))
        idx.add(make_precedent("node-b", 0.40, 0.30, 0.5, 0.40, "rejected"))
        idx.add(make_precedent("node-c", 0.75, 0.70, 0.8, 0.75, "extended"))
        summary = idx.pattern_summary()
        self.assertEqual(summary["count"], 3)
        self.assertEqual(summary["promoted"], 1)
        self.assertEqual(summary["rejected"], 1)
        self.assertEqual(summary["extended"], 1)
        self.assertAlmostEqual(summary["avg_fitness_promoted"], 0.88, places=5)

    def test_deterministic_seal(self):
        idx1 = PromotionPrecedentIndex()
        idx1.add(make_precedent("node-a", 0.92, 0.88, 1.0, 0.95, "promoted"))
        idx1.add(make_precedent("node-b", 0.40, 0.30, 0.5, 0.40, "rejected"))
        idx2 = PromotionPrecedentIndex()
        idx2.add(make_precedent("node-b", 0.40, 0.30, 0.5, 0.40, "rejected"))
        idx2.add(make_precedent("node-a", 0.92, 0.88, 1.0, 0.95, "promoted"))
        self.assertEqual(idx1.seal(), idx2.seal())

    def test_verifier_round_trip(self):
        idx = PromotionPrecedentIndex()
        idx.add(make_precedent("node-a", 0.92, 0.88, 1.0, 0.95, "promoted"))
        seal = idx.seal()
        self.assertTrue(PrecedentIndexVerifier.verify(idx, seal))
        self.assertFalse(PrecedentIndexVerifier.verify(idx, "0" * 64))


if __name__ == "__main__":
    unittest.main()
