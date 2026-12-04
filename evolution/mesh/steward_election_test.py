"""Tests for StewardElection."""
from steward_election import StewardElection


def test_clean_election_on_missed_heartbeats():
    se = StewardElection()
    se.add_candidate("p1", 0.9, clean_streak=10)
    se.add_candidate("p2", 0.7)
    se.record_missed_heartbeat()
    se.record_missed_heartbeat()
    steward = se.elect()
    assert steward is not None
    assert steward.peer_id == "p1"
    assert steward.active is True


def test_chamber_alignment_bonus():
    se = StewardElection()
    se.add_candidate("p1", 0.8, alignment=1.0)   # perfect alignment
    se.add_candidate("p2", 0.85, alignment=0.0) # no alignment
    se.record_missed_heartbeat()
    se.record_missed_heartbeat()
    steward = se.elect()
    # p1: 0.8 + 0.10*100 = 10.8; p2: 0.85 + 0 = 0.85
    assert steward.peer_id == "p1"


def test_trust_floor_rejection():
    se = StewardElection()
    se.add_candidate("p1", 0.2)  # below 0.3 floor
    se.record_missed_heartbeat()
    se.record_missed_heartbeat()
    assert se.elect() is None


def test_handback_dissolves_steward():
    se = StewardElection()
    se.add_candidate("p1", 0.9)
    se.record_missed_heartbeat()
    se.record_missed_heartbeat()
    se.elect()
    se.handback()
    assert se.current_steward is None
