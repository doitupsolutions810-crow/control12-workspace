"""Tests for PreauthorizedResponse."""
from preauthorized_response import (
    PreauthorizedResponse, ThreatFamily, Preauthorization)


def test_partition_cluster_produces_scoped_preauth():
    pr = PreauthorizedResponse()
    vec = [0.9, 0.1, 0.2]
    pr.record_justification("c1", ThreatFamily.PARTITION, vec, "isolate-laggard")
    pr.record_justification("c2", ThreatFamily.PARTITION, [0.88, 0.12, 0.19], "isolate-laggard")
    auth = pr.draft_preauthorization([0.91, 0.09, 0.21], ThreatFamily.PARTITION)
    assert auth is not None
    assert auth.family == ThreatFamily.PARTITION
    assert auth.is_valid()
    assert auth.invoke() is True
    assert auth.invoked is True


def test_novel_threat_refuses_preauth():
    pr = PreauthorizedResponse()
    pr.record_justification("c1", ThreatFamily.PARTITION, [0.9, 0.1], "scope-a")
    auth = pr.draft_preauthorization([0.1, 0.9], ThreatFamily.KEY_COMPROMISE)
    assert auth is None


def test_expired_preauth_rejects():
    pr = PreauthorizedResponse()
    vec = [0.5, 0.5]
    pr.record_justification("c1", ThreatFamily.TRUST_COLLAPSE, vec, "narrow")
    auth = pr.draft_preauthorization(vec, ThreatFamily.TRUST_COLLAPSE)
    assert auth is not None
    auth.expiry = 0  # force expiry
    assert auth.is_valid() is False
    assert auth.invoke() is False


def test_crisis_frequency_counts_window():
    pr = PreauthorizedResponse()
    pr.record_justification("c1", ThreatFamily.PARTITION, [0.1], "a")
    pr.record_justification("c2", ThreatFamily.PARTITION, [0.2], "b")
    assert pr.crisis_frequency() == 2
