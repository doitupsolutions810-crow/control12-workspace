import hashlib
import json
import unittest

from review_session_trigger import (
    CrisisMarker,
    ReviewSessionTrigger,
    ReviewSessionVerifier,
    ReviewTrigger,
)


def _marker(session_id, generation, lockout_count, ts):
    payload = {"session_id": session_id, "generation": generation,
               "lockout_count": lockout_count, "timestamp": ts}
    h = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return CrisisMarker(session_id, generation, lockout_count, ts, h)


class TestReviewSessionTrigger(unittest.TestCase):
    def test_single_crisis_seals_review_session(self):
        m = _marker("s1", 12, 3, "2026-12-04T19:00:00Z")
        session = ReviewSessionTrigger([m]).evaluate()
        self.assertIsNotNone(session)
        self.assertEqual(session.trigger, ReviewTrigger.SINGLE_CRISIS)
        self.assertIsNone(session.proposed_amendment)
        self.assertTrue(ReviewSessionVerifier.verify(session))

    def test_crisis_cluster_auto_proposes_amendment(self):
        markers = [
            _marker(f"s{i}", 12 + i, 3, f"2026-12-0{i}T19:00:00Z")
            for i in range(1, 4)
        ]
        session = ReviewSessionTrigger(markers).evaluate()
        self.assertEqual(session.trigger, ReviewTrigger.CRISIS_CLUSTER)
        self.assertIsNotNone(session.proposed_amendment)
        self.assertIn("emergency_thresholds", session.proposed_amendment)
        self.assertTrue(ReviewSessionVerifier.verify(session))

    def test_no_crisis_produces_nothing(self):
        session = ReviewSessionTrigger([]).evaluate()
        self.assertIsNone(session)

    def test_deterministic_seal(self):
        m = _marker("s1", 12, 3, "2026-12-04T19:00:00Z")
        a = ReviewSessionTrigger([m]).evaluate().sealed_hash
        b = ReviewSessionTrigger([m]).evaluate().sealed_hash
        self.assertEqual(a, b)

    def test_tampered_seal_fails(self):
        m = _marker("s1", 12, 3, "2026-12-04T19:00:00Z")
        session = ReviewSessionTrigger([m]).evaluate()
        session.sealed_hash = "0" * 64
        self.assertFalse(ReviewSessionVerifier.verify(session))


if __name__ == "__main__":
    unittest.main()
