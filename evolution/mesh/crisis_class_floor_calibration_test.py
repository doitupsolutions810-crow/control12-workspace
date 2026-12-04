"""Tests for per-crisis-class lived-experience floor calibration."""

from __future__ import annotations

import unittest

from crisis_class_floor_calibration import (
    CalibrationRegistry,
    ClassifiedFloorMarkdownRenderer,
    ClassifiedFloorVerifier,
    CrisisClass,
    CrisisClassConfig,
    CrisisClassFloorCalibrator,
)
from lived_experience_quorum_floor import VoterWeight


class TestCrisisClassFloorCalibrator(unittest.TestCase):
    def setUp(self):
        self.calibrator = CrisisClassFloorCalibrator()

    def _voters(self, lived_share: float, n: int = 5) -> list:
        voters = []
        for i in range(n):
            lived = i < int(n * lived_share)
            voters.append(
                VoterWeight(
                    voter_id=f"v{i}",
                    memory_weight=1.0,
                    lived_experience=lived,
                    crisis_id="crisis-1",
                )
            )
        return voters

    def test_existential_requires_highest_floor(self):
        voters = self._voters(0.55)
        reading = self.calibrator.evaluate(
            "crisis-1", CrisisClass.EXISTENTIAL, voters
        )
        self.assertFalse(reading.passes)
        self.assertEqual(reading.class_floor, 0.60)

    def test_existential_passes_at_threshold(self):
        voters = self._voters(0.60)
        reading = self.calibrator.evaluate(
            "crisis-1", CrisisClass.EXISTENTIAL, voters
        )
        self.assertTrue(reading.passes)

    def test_advisory_accepts_low_share(self):
        voters = self._voters(0.20)
        reading = self.calibrator.evaluate(
            "crisis-1", CrisisClass.ADVISORY, voters
        )
        self.assertTrue(reading.passes)
        self.assertEqual(reading.class_floor, 0.15)

    def test_routine_between_existential_and_advisory(self):
        voters = self._voters(0.35)
        reading = self.calibrator.evaluate(
            "crisis-1", CrisisClass.ROUTINE, voters
        )
        self.assertTrue(reading.passes)
        self.assertEqual(reading.class_floor, 0.30)

    def test_systemic_mid_threshold(self):
        voters = self._voters(0.45)
        reading = self.calibrator.evaluate(
            "crisis-1", CrisisClass.SYSTEMIC, voters
        )
        self.assertFalse(reading.passes)
        self.assertEqual(reading.class_floor, 0.50)

    def test_calibrate_retunes_single_class(self):
        updated = self.calibrator.calibrate(CrisisClass.ROUTINE, 0.45)
        self.assertEqual(
            updated.config.floor_for(CrisisClass.ROUTINE), 0.45
        )
        self.assertEqual(
            updated.config.floor_for(CrisisClass.EXISTENTIAL), 0.60
        )

    def test_invalid_floor_rejected(self):
        with self.assertRaises(ValueError):
            CrisisClassConfig(
                floors={CrisisClass.EXISTENTIAL: 1.5}
            )

    def test_seal_verifies(self):
        voters = self._voters(0.60)
        reading = self.calibrator.evaluate(
            "crisis-1", CrisisClass.EXISTENTIAL, voters
        )
        self.assertTrue(ClassifiedFloorVerifier.verify(reading))

    def test_markdown_renders(self):
        voters = self._voters(0.60)
        reading = self.calibrator.evaluate(
            "crisis-1", CrisisClass.EXISTENTIAL, voters
        )
        md = ClassifiedFloorMarkdownRenderer.render(reading)
        self.assertIn("Crisis-Class Floor Calibration", md)
        self.assertIn("existential", md)
        self.assertIn("PASSES", md)


class TestCalibrationRegistry(unittest.TestCase):
    def test_records_and_seals(self):
        registry = CalibrationRegistry()
        h1 = registry.record(
            CrisisClass.ROUTINE, 0.30, 0.45, "raised after near-miss"
        )
        self.assertEqual(len(registry.entries()), 1)
        self.assertTrue(h1)
        h2 = registry.seal_hash()
        self.assertNotEqual(h1, h2)


if __name__ == "__main__":
    unittest.main()
