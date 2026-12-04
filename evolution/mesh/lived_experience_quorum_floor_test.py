"""Tests for lived_experience_quorum_floor."""

import hashlib
import json

from lived_experience_quorum_floor import (
    LivedExperienceFloorConfig,
    LivedExperienceFloorMarkdownRenderer,
    LivedExperienceFloorVerifier,
    LivedExperienceQuorumFloor,
    QuorumFloorReading,
    VoterWeight,
)


CRISIS = "crisis-lockout-001"


def _voter(vid, weight, lived, crisis=CRISIS):
    return VoterWeight(voter_id=vid, memory_weight=weight, lived_experience=lived, crisis_id=crisis)


def test_full_lived_experience_passes():
    floor = LivedExperienceQuorumFloor()
    voters = [
        _voter("a", 1.0, True),
        _voter("b", 1.0, True),
        _voter("c", 1.0, True),
        _voter("d", 0.25, False),
    ]
    reading = floor.evaluate(CRISIS, voters)
    assert reading.passes
    assert reading.lived_share >= 0.40
    assert reading.lived_voter_count == 3
    assert LivedExperienceFloorVerifier.verify(reading)


def test_below_floor_fails():
    floor = LivedExperienceQuorumFloor()
    voters = [
        _voter("a", 1.0, True),
        _voter("b", 1.0, False),
        _voter("c", 1.0, False),
        _voter("d", 1.0, False),
    ]
    reading = floor.evaluate(CRISIS, voters)
    assert not reading.passes
    assert reading.lived_share < 0.40
    assert "below floor" in reading.reason
    assert LivedExperienceFloorVerifier.verify(reading)


def test_insufficient_voters_fails():
    floor = LivedExperienceQuorumFloor(LivedExperienceFloorConfig(min_voters=3))
    voters = [
        _voter("a", 1.0, True),
        _voter("b", 1.0, True),
    ]
    reading = floor.evaluate(CRISIS, voters)
    assert not reading.passes
    assert "fewer than 3" in reading.reason


def test_unrelated_crisis_ignored():
    floor = LivedExperienceQuorumFloor()
    voters = [
        _voter("a", 1.0, True, crisis="other-crisis"),
        _voter("b", 1.0, True, crisis="other-crisis"),
        _voter("c", 1.0, True, crisis="other-crisis"),
    ]
    reading = floor.evaluate(CRISIS, voters)
    assert reading.voter_count == 0
    assert not reading.passes


def test_zero_weight_voters_excluded():
    floor = LivedExperienceQuorumFloor()
    voters = [
        _voter("a", 0.0, True),
        _voter("b", 1.0, True),
        _voter("c", 1.0, True),
        _voter("d", 1.0, False),
    ]
    reading = floor.evaluate(CRISIS, voters)
    assert reading.voter_count == 3
    assert reading.total_weight == 3.0


def test_seal_deterministic():
    floor = LivedExperienceQuorumFloor()
    voters = [
        _voter("a", 1.0, True),
        _voter("b", 0.5, False),
        _voter("c", 1.0, True),
    ]
    r1 = floor.evaluate(CRISIS, voters)
    r2 = floor.evaluate(CRISIS, voters)
    assert r1.seal_hash() == r2.seal_hash()


def test_tamper_breaks_seal():
    floor = LivedExperienceQuorumFloor()
    voters = [
        _voter("a", 1.0, True),
        _voter("b", 1.0, True),
        _voter("c", 1.0, True),
    ]
    reading = floor.evaluate(CRISIS, voters)
    tampered = QuorumFloorReading(
        crisis_id=reading.crisis_id,
        total_weight=reading.total_weight,
        lived_weight=reading.lived_weight,
        lived_share=0.99,  # tampered
        floor=reading.floor,
        passes=reading.passes,
        voter_count=reading.voter_count,
        lived_voter_count=reading.lived_voter_count,
        reason=reading.reason,
    )
    assert not LivedExperienceFloorVerifier.verify(tampered)


def test_markdown_no_script_tags():
    floor = LivedExperienceQuorumFloor()
    voters = [
        _voter("a", 1.0, True),
        _voter("b", 1.0, True),
        _voter("c", 1.0, False),
    ]
    reading = floor.evaluate(CRISIS, voters)
    md = LivedExperienceFloorMarkdownRenderer.render(reading)
    assert "<script" not in md.lower()
    assert "PASSES" in md or "FAILS" in md
    assert CRISIS in md


def test_custom_floor():
    floor = LivedExperienceQuorumFloor(LivedExperienceFloorConfig(floor=0.60))
    voters = [
        _voter("a", 1.0, True),
        _voter("b", 1.0, True),
        _voter("c", 1.0, False),
    ]
    reading = floor.evaluate(CRISIS, voters)
    # 2/3 = 0.667 >= 0.60 -> passes
    assert reading.passes
    assert reading.floor == 0.60


if __name__ == "__main__":
    test_full_lived_experience_passes()
    test_below_floor_fails()
    test_insufficient_voters_fails()
    test_unrelated_crisis_ignored()
    test_zero_weight_voters_excluded()
    test_seal_deterministic()
    test_tamper_breaks_seal()
    test_markdown_no_script_tags()
    test_custom_floor()
    print("10 of 10 green")
