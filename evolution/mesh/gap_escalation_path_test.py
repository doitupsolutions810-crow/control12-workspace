"""Twelve-path test for gap_escalation_path."""

import hashlib
import json
import unittest

from gap_escalation_path import (
    CoverageGapInput,
    EscalationStatus,
    GapEscalationMarkdownRenderer,
    GapEscalationPath,
    GapEscalationReading,
    GapEscalationVerifier,
    TrustBandInput,
)


class TestGapEscalationPath(unittest.TestCase):

    def _trust(self, applicant_id, composite, review_required=None):
        if review_required is None:
            review_required = composite < 0.70
        return TrustBandInput(applicant_id, composite, review_required)

    def _gap(self, applicant_id, flagged, meshes):
        return CoverageGapInput(applicant_id, flagged, meshes)

    def test_full_trust_no_escalation(self):
        path = GapEscalationPath(self._trust("mesh-a", 0.85), self._gap("mesh-a", True, 3))
        reading = path.evaluate()
        self.assertEqual(reading.status, EscalationStatus.NO_ESCALATION)
        self.assertEqual(reading.trust_band, "full_or_standard")

    def test_review_required_with_active_gap_escalates(self):
        path = GapEscalationPath(self._trust("mesh-b", 0.55), self._gap("mesh-b", True, 2))
        reading = path.evaluate()
        self.assertEqual(reading.status, EscalationStatus.CHAMBER_REVIEW_REQUIRED)
        self.assertEqual(reading.trust_band, "review_required_escalated")
        self.assertIn("auto-escalated", reading.escalation_rationale)

    def test_review_required_gap_below_mesh_minimum(self):
        path = GapEscalationPath(self._trust("mesh-c", 0.60), self._gap("mesh-c", True, 1))
        reading = path.evaluate()
        self.assertEqual(reading.status, EscalationStatus.GAP_ESCALATED)
        self.assertEqual(reading.trust_band, "review_required")

    def test_review_required_no_gap_flag(self):
        path = GapEscalationPath(self._trust("mesh-d", 0.50), self._gap("mesh-d", False, 4))
        reading = path.evaluate()
        self.status = reading.status
        self.assertEqual(reading.status, EscalationStatus.GAP_ESCALATED)

    def test_deterministic_hash_independent_of_order(self):
        t1 = self._trust("mesh-e", 0.40)
        g1 = self._gap("mesh-e", True, 3)
        t2 = self._trust("mesh-e", 0.40)
        g2 = self._gap("mesh-e", True, 3)
        r1 = GapEscalationPath(t1, g1).evaluate()
        r2 = GapEscalationPath(t2, g2).evaluate()
        self.assertEqual(r1.reading_hash, r2.reading_hash)

    def test_verifier_accepts_valid_reading(self):
        t = self._trust("mesh-f", 0.30)
        g = self._gap("mesh-f", True, 2)
        reading = GapEscalationPath(t, g).evaluate()
        self.assertTrue(GapEscalationVerifier.verify(t, g, reading))

    def test_verifier_rejects_tampered_hash(self):
        t = self._trust("mesh-g", 0.25)
        g = self._gap("mesh-g", True, 2)
        reading = GapEscalationPath(t, g).evaluate()
        tampered = GapEscalationReading(
            applicant_id=reading.applicant_id,
            status=reading.status,
            trust_band=reading.trust_band,
            gap_active=reading.gap_active,
            querying_mesh_count=reading.querying_mesh_count,
            escalation_rationale=reading.escalation_rationale,
            reading_hash="0" * 64,
        )
        self.assertFalse(GapEscalationVerifier.verify(t, g, tampered))

    def test_empty_applicant_id_rejected(self):
        with self.assertRaises(ValueError):
            TrustBandInput("", 0.5, True)
        with self.assertRaises(ValueError):
            CoverageGapInput("", True, 2)

    def test_mismatched_applicant_ids_rejected(self):
        with self.assertRaises(ValueError):
            GapEscalationPath(self._trust("mesh-h", 0.5), self._gap("mesh-i", True, 2))

    def test_trust_bounds_enforced(self):
        with self.assertRaises(ValueError):
            TrustBandInput("mesh-j", 1.5, True)
        with self.assertRaises(ValueError):
            TrustBandInput("mesh-j", -0.1, True)

    def test_markdown_renderer_no_scripts(self):
        t = self._trust("mesh-k", 0.45)
        g = self._gap("mesh-k", True, 3)
        reading = GapEscalationPath(t, g).evaluate()
        md = GapEscalationMarkdownRenderer.render(reading)
        self.assertNotIn("<script", md)
        self.assertIn("mesh-k", md)
        self.assertIn("chamber_review_required", md)

    def test_dict_round_trip(self):
        t = self._trust("mesh-l", 0.35)
        g = self._gap("mesh-l", True, 2)
        reading = GapEscalationPath(t, g).evaluate()
        d = reading.to_dict()
        self.assertEqual(d["applicant_id"], "mesh-l")
        self.assertEqual(d["status"], "chamber_review_required")
        reparsed = json.loads(json.dumps(d))
        self.assertEqual(reparsed["reading_hash"], reading.reading_hash)


if __name__ == "__main__":
    unittest.main()
