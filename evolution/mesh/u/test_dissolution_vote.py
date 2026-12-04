"""Tests for DissolutionVote."""
from dissolution_vote import DissolutionVote


def test_below_threshold_no_vote():
    dv = DissolutionVote()
    result = dv.check_trigger("fed-a", 0.65, "census-1")
    assert result is None


def test_at_threshold_proposal_seals():
    dv = DissolutionVote()
    prop = dv.check_trigger("fed-a", 0.70, "census-1")
    assert prop is not None
    assert prop.verify()
    assert prop.migrant_share == 0.70


def test_rejected_vote_resets_counter():
    dv = DissolutionVote()
    prop = dv.check_trigger("fed-a", 0.75, "census-2")
    dv.reject(prop)
    assert prop.rejected is True
    assert dv.active_counter == 0
    result = dv.check_trigger("fed-a", 0.80, "census-3")
    assert result is None
