"""Tests for RewireRule."""
from topology import RewireRule


def test_demotion_lowers_weight():
    r = RewireRule()
    r.add_peer("p1")
    r.record_partition("p1")
    assert r.connection_priority("p1") == 0.5


def test_promotion_grants_shortcut():
    r = RewireRule()
    r.add_peer("p2")
    for _ in range(30):
        r.record_clean_day("p2")
    assert r.peers["p2"].has_shortcut is True
    assert r.connection_priority("p2") == 1.5


def test_noop_equal_peers():
    r = RewireRule()
    r.add_peer("a")
    r.add_peer("b")
    assert r.connection_priority("a") == r.connection_priority("b")
