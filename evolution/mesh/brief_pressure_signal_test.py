"""Twelve-path test suite for brief_pressure_signal."""

import hashlib
import json
import unittest

from brief_pressure_signal import (
    BriefEntry,
    BriefPressureError,
    BriefPressureMarkdownRenderer,
    BriefPressureReading,
    BriefPressureSignal,
    BriefPressureVerifier,
    DuplicateBriefHashError,
    EmptyChainError,
    LineagePressureProfile,
    MANDATE_SHIFT_THRESHOLD,
)


def _entry(brief_hash, election_id, lineage_id, silence=False, unwitnessed=False,
           re=0.0, pr=0.0, cont=1.0):
    return BriefEntry(
        brief_hash=brief_hash,
        election_id=election_id,
        lineage_id=lineage_id,
        chamber_silence_active=silence,
        unwitnessed_cycles_active=unwitnessed,
        reengagement_weight=re,
        polling_restoration_weight=pr,
        continuation_weight=cont,
    )


class TestBriefPressureSignal(unittest.TestCase):

    def test_clean_lineage_zero_pressure(self):
        entries = [
            _entry("b1", "e1", "L1"),
            _entry("b2", "e2", "L1"),
            _entry("b3", "e3", "L1"),
        ]
        signal = BriefPressureSignal(entries)
        profile = signal.profile_lineage("L1")
        self.assertEqual(profile.pressure_ratio, 0.0)
        self.assertEqual(profile.mandate_shifted_count, 0)
        self.assertTrue(BriefPressureVerifier.verify_profile(profile))

    def test_fully_shifted_lineage_full_pressure(self):
        entries = [
            _entry("b1", "e1", "L1", silence=True, re=0.35, pr=0.35, cont=0.30),
            _entry("b2", "e2", "L1", unwitnessed=True, re=0.35, pr=0.35, cont=0.30),
        ]
        signal = BriefPressureSignal(entries)
        profile = signal.profile_lineage("L1")
        self.assertEqual(profile.pressure_ratio, 1.0)
        self.assertEqual(profile.mandate_shifted_count, 2)

    def test_mixed_lineage_linear_ratio(self):
        entries = [
            _entry("b1", "e1", "L1", silence=True, re=0.35, pr=0.35, cont=0.30),
            _entry("b2", "e2", "L1"),
            _entry("b3", "e3", "L1"),
            _entry("b4", "e4", "L1"),
        ]
        signal = BriefPressureSignal(entries)
        profile = signal.profile_lineage("L1")
        self.assertAlmostEqual(profile.pressure_ratio, 0.25)

    def test_multi_lineage_composite(self):
        entries = [
            _entry("b1", "e1", "L1", silence=True, re=0.35, pr=0.35, cont=0.30),
            _entry("b2", "e2", "L2"),
            _entry("b3", "e3", "L2", unwitnessed=True, re=0.35, pr=0.35, cont=0.30),
        ]
        signal = BriefPressureSignal(entries)
        reading = signal.read()
        self.assertAlmostEqual(reading.composite_pressure, 1.0)
        self.assertIn("L1", reading.elevated_lineages)
        self.assertIn("L2", reading.elevated_lineages)
        self.assertTrue(BriefPressureVerifier.verify_reading(reading))

    def test_empty_chain_rejects(self):
        with self.assertRaises(EmptyChainError):
            BriefPressureSignal([])

    def test_duplicate_brief_hash_rejects(self):
        entries = [
            _entry("b1", "e1", "L1"),
            _entry("b1", "e2", "L1"),
        ]
        with self.assertRaises(DuplicateBriefHashError):
            BriefPressureSignal(entries)

    def test_duplicate_election_id_rejects(self):
        entries = [
            _entry("b1", "e1", "L1"),
            _entry("b2", "e1", "L1"),
        ]
        with self.assertRaises(BriefPressureError):
            BriefPressureSignal(entries)

    def test_weights_must_sum_to_one(self):
        with self.assertRaises(BriefPressureError):
            _entry("b1", "e1", "L1", re=0.5, pr=0.5, cont=0.5)

    def test_negative_weight_rejects(self):
        with self.assertRaises(BriefPressureError):
            _entry("b1", "e1", "L1", re=-0.1, pr=0.5, cont=0.6)

    def test_deterministic_seal(self):
        entries = [
            _entry("b1", "e1", "L1", silence=True, re=0.35, pr=0.35, cont=0.30),
            _entry("b2", "e2", "L1"),
        ]
        r1 = BriefPressureSignal(entries).read()
        r2 = BriefPressureSignal(entries).read()
        self.assertEqual(r1.seal, r2.seal)

    def test_tamper_detection(self):
        entries = [
            _entry("b1", "e1", "L1", silence=True, re=0.35, pr=0.35, cont=0.30),
        ]
        profile = BriefPressureSignal(entries).profile_lineage("L1")
        tampered = LineagePressureProfile(
            lineage_id=profile.lineage_id,
            total_elections=profile.total_elections,
            mandate_shifted_count=profile.mandate_shifted_count,
            pressure_ratio=0.0,  # forged
            max_reengagement_weight=profile.max_reengagement_weight,
            max_polling_restoration_weight=profile.max_polling_restoration_weight,
            seal=profile.seal,
        )
        self.assertFalse(BriefPressureVerifier.verify_profile(tampered))

    def test_markdown_no_scripts(self):
        entries = [
            _entry("b1", "e1", "L1", silence=True, re=0.35, pr=0.35, cont=0.30),
            _entry("b2", "e2", "L2"),
        ]
        reading = BriefPressureSignal(entries).read()
        md = BriefPressureMarkdownRenderer.render(reading)
        self.assertNotIn("<script", md.lower())
        self.assertIn("Brief-Pressure Signal", md)
        self.assertIn("L1", md)
        self.assertIn("L2", md)

    def test_elevated_threshold_custom(self):
        entries = [
            _entry("b1", "e1", "L1", silence=True, re=0.35, pr=0.35, cont=0.30),
            _entry("b2", "e2", "L1"),
        ]
        signal = BriefPressureSignal(entries)
        reading = signal.read(elevated_threshold=0.6)
        self.assertEqual(reading.elevated_lineages, tuple())  # 0.5 < 0.6

    def test_no_entries_for_lineage(self):
        entries = [
            _entry("b1", "e1", "L1"),
        ]
        signal = BriefPressureSignal(entries)
        with self.assertRaises(BriefPressureError):
            signal.profile_lineage("UNKNOWN")

    def test_mandate_shift_threshold_boundary(self):
        # Exactly at threshold should NOT count as shifted
        entries = [
            _entry("b1", "e1", "L1", re=MANDATE_SHIFT_THRESHOLD, pr=0.0, cont=1.0 - MANDATE_SHIFT_THRESHOLD),
        ]
        entry = entries[0]
        self.assertFalse(entry.mandate_shifted)
        # Just above threshold should count
        entries2 = [
            _entry("b1", "e1", "L1", re=MANDATE_SHIFT_THRESHOLD + 0.01, pr=0.0, cont=1.0 - MANDATE_SHIFT_THRESHOLD - 0.01),
        ]
        self.assertTrue(entries2[0].mandate_shifted)


if __name__ == "__main__":
    unittest.main()
