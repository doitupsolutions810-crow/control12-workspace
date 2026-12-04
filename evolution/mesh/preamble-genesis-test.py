"""Tests for the preamble genesis chapter module."""

import hashlib
import json
import unittest

from preamble_genesis import (
    GenesisChapter,
    GenesisChapterVerifier,
    PreambleGenesis,
    TimelineEntry,
)


class TestPreambleGenesis(unittest.TestCase):

    def _entry(self, etype, direction, ts, seal="ok"):
        return TimelineEntry(entry_type=etype, direction=direction,
                             timestamp=ts, seal=seal)

    def test_empty_timeline_produces_unformed_chapter(self):
        gen = PreambleGenesis([])
        chapter = gen.compose()
        self assertEqual(chapter.dominant_posture, "unformed")
        self.assertEqual(chapter.total_threshold_changes, 0)
        self.assertTrue(GenesisChapterVerifier.verify(chapter))

    def test_rigidity_posture_from_lock_choices(self):
        timeline = [
            self._entry("parameter_choice", "lock", "2026-01-01"),
            self._entry("parameter_choice", "lock", "2026-02-01"),
            self._entry("threshold_change", "tighten", "2026-03-01"),
        ]
        chapter = PreambleGenesis(timeline).compose()
        self.assertEqual(chapter.dominant_posture, "rigidity")
        self.assertEqual(chapter.total_parameter_choices, 2)
        self.assertEqual(chapter.total_threshold_changes, 1)

    def test_flexibility_posture_from_float_choices(self):
        timeline = [
            self._entry("parameter_choice", "float", "2026-01-01"),
            self._entry("parameter_choice", "float", "2026-02-01"),
            self._entry("parameter_choice", "float", "2026-03-01"),
        ]
        chapter = PreambleGenesis(timeline).compose()
        self.assertEqual(chapter.dominant_posture, "flexibility")

    def test_balanced_posture_on_tie(self):
        timeline = [
            self._entry("parameter_choice", "lock", "2026-01-01"),
            self._entry("parameter_choice", "float", "2026-02-01"),
        ]
        chapter = PreambleGenesis(timeline).compose()
        self.assertEqual(chapter.dominant_posture, "balanced")

    def test_deterministic_seal_across_rebuilds(self):
        timeline = [
            self._entry("threshold_change", "tighten", "2026-01-01"),
            self._entry("parameter_choice", "float", "2026-02-01"),
        ]
        c1 = PreambleGenesis(timeline).compose(chapter_id="gen-a")
        c2 = PreambleGenesis(timeline).compose(chapter_id="gen-a")
        self.assertEqual(c1.payload_hash, c2.payload_hash)

    def test_tampered_hash_fails_verification(self):
        timeline = [self._entry("threshold_change", "loosen", "2026-01-01")]
        chapter = PreambleGenesis(timeline).compose()
        chapter.payload_hash = "0" * 64
        self.assertFalse(GenesisChapterVerifier.verify(chapter))

    def test_markdown_render_contains_key_fields(self):
        timeline = [
            self._entry("threshold_change", "tighten", "2026-01-01"),
            self._entry("parameter_choice", "lock", "2026-02-01"),
        ]
        chapter = PreambleGenesis(timeline).compose()
        md = PreambleGenesis(timeline).render_markdown(chapter)
        self.assertIn("Preamble Genesis", md)
        self.assertIn("rigidity", md)
        self.assertIn("Threshold changes: 1", md)
        self.assertIn("Parameter choices: 1", md)

    def test_timeline_span_uses_first_and_last(self):
        timeline = [
            self._entry("threshold_change", "tighten", "2026-01-01"),
            self._entry("threshold_change", "loosen", "2026-06-01"),
        ]
        chapter = PreambleGenesis(timeline).compose()
        self.assertEqual(chapter.timeline_span, "2026-01-01 to 2026-06-01")


if __name__ == "__main__":
    unittest.main()
