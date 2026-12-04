"""Tests for cross_federation_erosion_signal."""

import hashlib
import json
import unittest

from cross_federation_erosion_signal import (
    CrossFederationErosionSignal,
    ErosionSignalMarkdownRenderer,
    ErosionSignalVerifier,
    FederationErosionInput,
)


def _inp(fid: str, existential: float, systemic: float = 0.1, near_miss: float = 0.2, ih: str = "hash-1") -> FederationErosionInput:
    return FederationErosionInput(
        federation_id=fid,
        existential_breach_rate=existential,
        systemic_breach_rate=systemic,
        near_miss_pressure=near_miss,
        index_hash=ih,
    )


class TestErosionSignal(unittest.TestCase):
    def test_parallel_breach_detected(self):
        inputs = [
            _inp("fed-a", 0.5, systemic=0.3),
            _inp("fed-b", 0.6, systemic=0.4),
            _inp("fed-c", 0.1),
        ]
        signal = CrossFederationErosionSignal(inputs).evaluate()
        self.assertIsNotNone(signal)
        assert signal is not None
        self.assertEqual(signal.parallel_breach_count, 2)
        self.assertIn("fed-a", signal.participating_federations)
        self.assertIn("fed-b", signal.participating_federations)
        self.assertNotIn("fed-c", signal.participating_federations)
        self.assertGreater(signal.mean_existential_breach_rate, 0.4)

    def test_single_breach_returns_none(self):
        inputs = [
            _inp("fed-a", 0.8),
            _inp("fed-b", 0.1),
        ]
        self.assertIsNone(CrossFederationErosionSignal(inputs).evaluate())

    def test_below_threshold_returns_none(self):
        inputs = [
            _inp("fed-a", 0.2),
            _inp("fed-b", 0.25),
        ]
        self.assertIsNone(CrossFederationErosionSignal(inputs).evaluate())

    def test_severity_critical(self):
        inputs = [
            _inp("fed-a", 0.9, systemic=0.8),
            _inp("fed-b", 0.85, systemic=0.7),
        ]
        signal = CrossFederationErosionSignal(inputs).evaluate()
        assert signal is not None
        self.assertEqual(signal.severity, "critical")

    def test_severity_watch(self):
        inputs = [
            _inp("fed-a", 0.35, systemic=0.1),
            _inp("fed-b", 0.32, systemic=0.1),
        ]
        signal = CrossFederationErosionSignal(inputs).evaluate()
        assert signal is not None
        self.assertEqual(signal.severity, "watch")

    def test_deterministic_hash(self):
        inputs = [
            _inp("fed-b", 0.5, ih="h2"),
            _inp("fed-a", 0.6, ih="h1"),
        ]
        s1 = CrossFederationErosionSignal(inputs).evaluate()
        s2 = CrossFederationErosionSignal(list(reversed(inputs))).evaluate()
        assert s1 is not None and s2 is not None
        self.assertEqual(s1.reading_hash, s2.reading_hash)

    def test_verifier_accepts(self):
        inputs = [
            _inp("fed-a", 0.5, systemic=0.3),
            _inp("fed-b", 0.6, systemic=0.4),
        ]
        signal = CrossFederationErosionSignal(inputs).evaluate()
        assert signal is not None
        self.assertTrue(ErosionSignalVerifier.verify(signal, inputs))

    def test_verifier_rejects_tamper(self):
        inputs = [
            _inp("fed-a", 0.5, systemic=0.3),
            _inp("fed-b", 0.6, systemic=0.4),
        ]
        signal = CrossFederationErosionSignal(inputs).evaluate()
        assert signal is not None
        tampered_inputs = [
            _inp("fed-a", 0.9, systemic=0.9),
            _inp("fed-b", 0.9, systemic=0.9),
        ]
        self.assertFalse(ErosionSignalVerifier.verify(signal, tampered_inputs))

    def test_duplicate_federation_rejected(self):
        inputs = [
            _inp("fed-a", 0.5),
            _inp("fed-a", 0.6),
        ]
        with self.assertRaises(ValueError):
            CrossFederationErosionSignal(inputs)

    def test_fewer_than_two_federations_rejected(self):
        with self.assertRaises(ValueError):
            CrossFederationErosionSignal([_inp("fed-a", 0.5)])

    def test_markdown_no_script(self):
        inputs = [
            _inp("fed-a", 0.5, systemic=0.3),
            _inp("fed-b", 0.6, systemic=0.4),
        ]
        signal = CrossFederationErosionSignal(inputs).evaluate()
        md = ErosionSignalMarkdownRenderer.render(signal)
        self.assertNotIn("<script", md.lower())
        self.assertIn("Cross-Federation Erosion Signal", md)
        self.assertIn("fed-a", md)

    def test_markdown_empty_state(self):
        md = ErosionSignalMarkdownRenderer.render(None)
        self.assertIn("No parallel breach pattern detected", md)

    def test_rate_bounds_enforced(self):
        with self.assertRaises(ValueError):
            _inp("fed-a", 1.5)


if __name__ == "__main__":
    unittest.main()
