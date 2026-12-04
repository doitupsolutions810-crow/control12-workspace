"""Tests for ratification-memory weighting."""

import hashlib
import json

from ratification_memory_weighting import (
    ABSENT_WEIGHT,
    FULL_WEIGHT,
    REDUCED_WEIGHT,
    RatificationMemoryReading,
    RatificationMemoryWeighter,
    RatificationMemoryWeighterVerifier,
    VoterMemory,
    WeightedVote,
)


RATIONALE_SEAL = "seal-origin-crisis-001"
LATER_SEAL = "seal-silence-gap-002"


def _voter(node_id, join_ts, oldest_seal, lived):
    return VoterMemory(
        node_id=node_id,
        join_timestamp=join_ts,
        oldest_reachable_seal=oldest_seal,
        rationale_seal=RATIONALE_SEAL,
        lived_through_rationale=lived,
    )


def test_full_weight_for_node_that_lived_through_rationale():
    v = _voter("n1", 100.0, RATIONALE_SEAL, True)
    assert v.weight() == FULL_WEIGHT


def test_reduced_weight_for_node_joining_after_rationale():
    v = _voter("n2", 200.0, LATER_SEAL, False)
    assert v.weight() == REDUCED_WEIGHT


def test_absent_weight_for_node_with_no_join_timestamp():
    v = _voter("n3", 0.0, "", False)
    assert v.weight() == ABSENT_WEIGHT


def test_memory_adjusted_score_favors_lived_experience():
    weighter = RatificationMemoryWeighter(quorum_threshold=0.5)
    voters = [
        _voter("n1", 50.0, RATIONALE_SEAL, True),   # lived through it
        _voter("n2", 300.0, LATER_SEAL, False),     # joined after
        _voter("n3", 400.0, LATER_SEAL, False),     # joined after
    ]
    votes = {"n1": "aye", "n2": "aye", "n3": "nay"}
    reading = weighter.evaluate("prop-1", RATIONALE_SEAL, voters, votes)
    # n1: 1.0, n2: 0.25, n3: 0.25 -> aye_memory = 1.25, total = 1.5 -> 0.833
    assert abs(reading.memory_adjusted_score - (1.25 / 1.5)) < 1e-9
    assert reading.quorum_met is True


def test_quorum_not_met_when_memory_weight_insufficient():
    weighter = RatificationMemoryWeighter(quorum_threshold=0.5)
    voters = [
        _voter("n1", 300.0, LATER_SEAL, False),
        _voter("n2", 400.0, LATER_SEAL, False),
    ]
    votes = {"n1": "aye", "n2": "aye"}
    reading = weighter.evaluate("prop-2", RATIONALE_SEAL, voters, votes)
    # total_memory = 0.5, threshold = 0.5 * 2 = 1.0 -> not met
    assert reading.quorum_met is False


def test_seal_is_deterministic_across_rebuilds():
    weighter = RatificationMemoryWeighter()
    voters = [
        _voter("n1", 50.0, RATIONALE_SEAL, True),
        _voter("n2", 300.0, LATER_SEAL, False),
    ]
    votes = {"n1": "aye", "n2": "nay"}
    r1 = weighter.evaluate("prop-3", RATIONALE_SEAL, voters, votes)
    r2 = weighter.evaluate("prop-3", RATIONALE_SEAL, voters, votes)
    assert r1.seal_hash() == r2.seal_hash()


def test_verifier_rejects_tampered_reading():
    weighter = RatificationMemoryWeighter()
    voters = [
        _voter("n1", 50.0, RATIONALE_SEAL, True),
    ]
    votes = {"n1": "aye"}
    reading = weighter.evaluate("prop-4", RATIONALE_SEAL, voters, votes)
    tampered = RatificationMemoryReading(
        proposal_id=reading.proposal_id,
        rationale_seal=reading.rationale_seal,
        votes=reading.votes,
        total_raw_weight=reading.total_raw_weight,
        total_memory_weight=999.0,  # tampered
        memory_adjusted_score=reading.memory_adjusted_score,
        quorum_met=reading.quorum_met,
        quorum_threshold=reading.quorum_threshold,
    )
    assert RatificationMemoryWeighterVerifier.verify(reading) is True
    assert RatificationMemoryWeighterVerifier.verify(tampered) is False


def test_invalid_vote_raises():
    weighter = RatificationMemoryWeighter()
    v = _voter("n1", 50.0, RATIONALE_SEAL, True)
    try:
        weighter.weight_vote(v, "abstain")
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_invalid_quorum_threshold_raises():
    try:
        RatificationMemoryWeighter(quorum_threshold=0.0)
        assert False, "expected ValueError"
    except ValueError:
        pass
    try:
        RatificationMemoryWeighter(quorum_threshold=1.5)
        assert False, "expected ValueError"
    except ValueError:
        pass


if __name__ == "__main__":
    test_full_weight_for_node_that_lived_through_rationale()
    test_reduced_weight_for_node_joining_after_rationale()
    test_absent_weight_for_node_with_no_join_timestamp()
    test_memory_adjusted_score_favors_lived_experience()
    test_quorum_not_met_when_memory_weight_insufficient()
    test_seal_is_deterministic_across_rebuilds()
    test_verifier_rejects_tampered_reading()
    test_invalid_vote_raises()
    test_invalid_quorum_threshold_raises()
    print("10/10 green")
