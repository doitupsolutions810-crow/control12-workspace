"""Tests for the threshold-change timeline."""

import hashlib
import json
import unittest
from datetime import datetime, timezone, timedelta

from threshold_change_timeline import (
    ThresholdEntry,
    ThresholdChangeTimeline,
    ThresholdTimelineVerifier,
)


def _entry(i: int, name="crisis_sensitivity", prev=0.5, new=0.6, direction="raised",
           verdict="justified", lockouts=2, ts=None) -> ThresholdEntry:
    t = ts or (datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(days=i)).isoformat()
    e = ThresholdEntry(
        entry_id=f"tc-{i}",
        timestamp=t,
        threshold_name=name,
        previous_value=prev,
        new_value=new,
        direction=direction,
        review_session_id=f"rs-{i}",
        verdict=verdict,
        lockout_count=lockouts,
        rationale_hash=hashlib.sha256(f"rationale-{i}".encode()).hexdigest(),
    )
    return e


class TestThresholdChangeTimeline(unittest.TestCase):

    def test_clean_append_and_chronological_order(self):
        tl = ThresholdChangeTimeline()
        e1 = _entry(0, ts=datetime(2026, 12, 3, tzinfo=timezone.utc).isoformat())
        e2 = _entry(1, ts=datetime(2026, 12, 1, tzinfo=timezone.utc).isoformat())
        tl.append(e1)
        tl.append(e2)
        order = [e.entry_id for e in tl.entries()]
        self.assertEqual(order, ["tc-1", "tc-0"])  # chronological

    def test_justified_requires_raised(self):
        e = _entry(0, direction="lowered", verdict="justified")
        tl = ThresholdChangeTimeline()
        with self.assertRaises(ValueError):
            tl.append(e)

    def test_overzealous_requires_lowered(self):
        e = _entry(0, direction="raised", verdict="overzealous")
        tl = ThresholdChangeTimeline()
        with self.assertRaises(ValueError):
            tl.append(e)

    def test_trend_tightening(self):
        tl = ThresholdChangeTimeline()
        tl.append(_entry(0))
        tl.append(_entry(1, prev=0.6, new=0.7))
        self.assertEqual(tl.trend("crisis_sensitivity"), "tightening")

    def test_trend_loosening(self):
        tl = ThresholdChangeTimeline()
        tl.append(_entry(0, direction="lowered", verdict="overzealous", prev=0.5, new=0.4))
        self.assertEqual(tl.trend("crisis_sensitivity"), "loosening")

    def test_trend_stable_on_mixed(self):
        tl = ThresholdChangeTimeline()
        tl.append(_entry(0))
        tl.append(_entry(1, direction="lowered", verdict="overzealous", prev=0.6, new=0.5))
        self.assertEqual(tl.trend("crisis_sensitivity"), "stable")

    def test_deterministic_seal(self):
        tl1 = ThresholdChangeTimeline()
        tl2 = ThresholdChangeTimeline()
        for i in range(3):
            tl1.append(_entry(i))
            tl2.append(_entry(i))
        self.assertEqual(tl1.seal().seal_hash, tl2.seal().seal_hash)

    def test_verifier_accepts_clean_seal(self):
        tl = ThresholdChangeTimeline()
        for i in range(2):
            tl.append(_entry(i))
        seal = tl.seal()
        self.assertTrue(ThresholdTimelineVerifier.verify(tl.entries(), seal.seal_hash))

    def test_verifier_rejects_tampered_entry(self):
        tl = ThresholdChangeTimeline()
        tl.append(_entry(0))
        seal = tl.seal()
        tampered = _entry(0, new=0.9)  # different value, same id
        self.assertFalse(ThresholdTimelineVerifier.verify([tampered], seal.seal_hash))

    def test_markdown_render_contains_entries(self):
        tl = ThresholdChangeTimeline()
        tl.append(_entry(0))
        md = tl.render_markdown()
        self.assertIn("Threshold Change Timeline", md)
        self.assertIn("tc-0", md)
        self.assertIn("raised", md)
        self.assertIn("justified", md)

    def test_for_threshold_filters(self):
        tl = ThresholdChangeTimeline()
        tl.append(_entry(0, name="crisis_sensitivity"))
        tl.append(_entry(1, name="witness_freshness"))
        self.assertEqual(len(tl.for_threshold("crisis_sensitivity")), 1)
        self.assertEqual(len(tl.for_threshold("witness_freshness")), 1)


if __name__ == "__main__":
    unittest.main()
