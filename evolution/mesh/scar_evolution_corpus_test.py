import hashlib
import json
import unittest

from scar_evolution_corpus import (
    Classification,
    DirectionalDriftQuery,
    ScarEvolutionCorpus,
    ScarEvolutionEntry,
)


def _entry(scar_id, old, new, ts, mesh="mesh-a", signs=2, root="abc123"):
    payload = {"scar_id": scar_id, "old": old.value, "new": new.value, "ts": ts, "mesh": mesh}
    seal = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return ScarEvolutionEntry(
        scar_id=scar_id,
        root_cause_hash=root,
        old_classification=old,
        new_classification=new,
        reclassification_seal=seal,
        timestamp=ts,
        proposing_mesh=mesh,
        cross_sign_count=signs,
    )


class TestScarEvolutionCorpus(unittest.TestCase):
    def test_duplicate_root_causes_merge_by_scar_id(self):
        corpus = ScarEvolutionCorpus()
        corpus.record(_entry("scar-1", Classification.FATAL, Classification.CONTEXTUAL, "2026-01-01"))
        corpus.record(_entry("scar-1", Classification.CONTEXTUAL, Classification.FATAL, "2026-02-01", mesh="mesh-b"))
        self.assertEqual(len(corpus.entries_for("scar-1")), 2)
        self.assertEqual(corpus.all_scars(), ["scar-1"])

    def test_directional_drift_softening(self):
        corpus = ScarEvolutionCorpus()
        corpus.record(_entry("scar-2", Classification.FATAL, Classification.CONTEXTUAL, "2026-01-01"))
        corpus.record(_entry("scar-2", Classification.CONTEXTUAL, Classification.CONTEXTUAL, "2026-03-01"))
        drift = DirectionalDriftQuery(corpus).query("scar-2")
        self.assertIsNotNone(drift)
        self.assertEqual(drift.direction, "softening")
        self.assertLess(drift.severity_delta, 0)
        self.assertGreater(drift.confidence, 0)

    def test_directional_drift_hardening(self):
        corpus = ScarEvolutionCorpus()
        corpus.record(_entry("scar-3", Classification.CONTEXTUAL, Classification.ESCALATED, "2026-01-01"))
        corpus.record(_entry("scar-3", Classification.ESCALATED, Classification.ESCALATED, "2026-04-01"))
        drift = DirectionalDriftQuery(corpus).query("scar-3")
        self.assertEqual(drift.direction, "hardening")
        self.assertGreater(drift.severity_delta, 0)

    def test_single_entry_returns_none(self):
        corpus = ScarEvolutionCorpus()
        corpus.record(_entry("scar-4", Classification.FATAL, Classification.CONTEXTUAL, "2026-01-01"))
        self.assertIsNone(DirectionalDriftQuery(corpus).query("scar-4"))

    def test_fleet_drift_excludes_stable(self):
        corpus = ScarEvolutionCorpus()
        corpus.record(_entry("scar-5", Classification.FATAL, Classification.CONTEXTUAL, "2026-01-01"))
        corpus.record(_entry("scar-5", Classification.CONTEXTUAL, Classification.CONTEXTUAL, "2026-02-01"))
        corpus.record(_entry("scar-6", Classification.CONTEXTUAL, Classification.CONTEXTUAL, "2026-01-01"))
        corpus.record(_entry("scar-6", Classification.CONTEXTUAL, Classification.CONTEXTUAL, "2026-02-01"))
        fleet = DirectionalDriftQuery(corpus).fleet_drift()
        self.assertEqual(len(fleet), 1)
        self.assertEqual(fleet[0].scar_id, "scar-5")

    def test_deterministic_seal(self):
        corpus = ScarEvolutionCorpus()
        corpus.record(_entry("scar-7", Classification.FATAL, Classification.CONTEXTUAL, "2026-01-01"))
        corpus.record(_entry("scar-7", Classification.CONTEXTUAL, Classification.FATAL, "2026-02-01"))
        q1 = DirectionalDriftQuery(corpus)
        q2 = DirectionalDriftQuery(corpus)
        self.assertEqual(q1.seal(), q2.seal())
        d1 = q1.query("scar-7")
        d2 = q2.query("scar-7")
        self.assertEqual(d1.seal(), d2.seal())

    def test_tampered_entry_breaks_corpus_seal(self):
        corpus = ScarEvolutionCorpus()
        e = _entry("scar-8", Classification.FATAL, Classification.CONTEXTUAL, "2026-01-01")
        corpus.record(e)
        good_seal = corpus.seal()
        e.reclassification_seal = "tampered"
        self.assertNotEqual(corpus.seal(), good_seal)


if __name__ == "__main__":
    unittest.main()
