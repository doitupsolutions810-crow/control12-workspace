import pytest

from governance_node import (
    AmendmentStatus,
    DeliberationVote,
    GovernanceNode,
    GovernanceNodeError,
    GovernanceNodeVerifier,
    PreambleAmendment,
    RatificationReading,
)


MESHES = ["mesh-a", "mesh-b", "mesh-c", "mesh-d"]


def _amendment(aid="amd-1", target="clause-3", text="new text", rationale="because"):
    return PreambleAmendment(
        amendment_id=aid,
        proposer_mesh="mesh-a",
        clause_target=target,
        proposed_text=text,
        rationale=rationale,
        proposed_at="2026-12-04T20:00:00Z",
    )


def _vote(mesh, v, rationale="ok", ts="2026-12-04T21:00:00Z"):
    return DeliberationVote(voter_mesh=mesh, vote=v, rationale=rationale, voted_at=ts)


def test_insufficient_meshes_rejected():
    with pytest.raises(GovernanceNodeError, match="minimum"):
        GovernanceNode(["mesh-a", "mesh-b"])


def test_clean_ratification():
    node = GovernanceNode(MESHES)
    amd = _amendment()
    votes = [
        _vote("mesh-a", "accept"),
        _vote("mesh-b", "accept"),
        _vote("mesh-c", "accept"),
        _vote("mesh-d", "abstain"),
    ]
    reading = node.deliberate(amd, votes, "2026-12-04T22:00:00Z")
    assert reading.status == AmendmentStatus.RATIFIED
    assert reading.quorum_met is True
    assert reading.accept_count == 3


def test_rejection():
    node = GovernanceNode(MESHES)
    amd = _amendment()
    votes = [
        _vote("mesh-a", "reject"),
        _vote("mesh-b", "reject"),
        _vote("mesh-c", "accept"),
        _vote("mesh-d", "abstain"),
    ]
    reading = node.deliberate(amd, votes, "2026-12-04T22:00:00Z")
    assert reading.status == AmendmentStatus.REJECTED


def test_deliberating_no_quorum():
    node = GovernanceNode(MESHES)
    amd = _amendment()
    votes = [
        _vote("mesh-a", "accept"),
        _vote("mesh-b", "abstain"),
    ]
    reading = node.deliberate(amd, votes, "2026-12-04T22:00:00Z")
    assert reading.status == AmendmentStatus.DELIBERATING
    assert reading.quorum_met is False


def test_non_ratified_voter_rejected():
    node = GovernanceNode(MESHES)
    amd = _amendment()
    votes = [
        _vote("mesh-a", "accept"),
        _vote("mesh-x", "accept"),
        _vote("mesh-b", "accept"),
    ]
    with pytest.raises(GovernanceNodeError, match="non-ratified voter"):
        node.deliberate(amd, votes, "2026-12-04T22:00:00Z")


def test_duplicate_voter_rejected():
    node = GovernanceNode(MESHES)
    amd = _amendment()
    votes = [
        _vote("mesh-a", "accept"),
        _vote("mesh-a", "reject"),
        _vote("mesh-b", "accept"),
    ]
    with pytest.raises(GovernanceNodeError, match="duplicate voter"):
        node.deliberate(amd, votes, "2026-12-04T22:00:00Z")


def test_invalid_vote_value_rejected():
    node = GovernanceNode(MESHES)
    amd = _amendment()
    votes = [
        _vote("mesh-a", "accept"),
        _vote("mesh-b", "maybe"),
        _vote("mesh-c", "accept"),
    ]
    with pytest.raises(GovernanceNodeError, match="invalid vote"):
        node.deliberate(amd, votes, "2026-12-04T22:00:00Z")


def test_empty_votes_rejected():
    node = GovernanceNode(MESHES)
    amd = _amendment()
    with pytest.raises(GovernanceNodeError, match="no votes cast"):
        node.deliberate(amd, [], "2026-12-04T22:00:00Z")


def test_deterministic_amendment_hash():
    a = _amendment()
    b = _amendment()
    assert a.amendment_hash == b.amendment_hash


def test_hash_diverges_on_text_change():
    a = _amendment(text="old")
    b = _amendment(text="new")
    assert a.amendment_hash != b.amendment_hash


def test_verifier_accepts_matching_reading():
    node = GovernanceNode(MESHES)
    amd = _amendment()
    votes = [
        _vote("mesh-a", "accept"),
        _vote("mesh-b", "accept"),
        _vote("mesh-c", "accept"),
    ]
    reading = node.deliberate(amd, votes, "2026-12-04T22:00:00Z")
    assert GovernanceNodeVerifier.verify(reading, amd) is True


def test_verifier_rejects_mismatched_amendment():
    node = GovernanceNode(MESHES)
    amd1 = _amendment(aid="amd-1")
    amd2 = _amendment(aid="amd-2")
    votes = [
        _vote("mesh-a", "accept"),
        _vote("mesh-b", "accept"),
        _vote("mesh-c", "accept"),
    ]
    reading = node.deliberate(amd1, votes, "2026-12-04T22:00:00Z")
    assert GovernanceNodeVerifier.verify(reading, amd2) is False


def test_vote_hash_deterministic():
    v1 = _vote("mesh-a", "accept")
    v2 = _vote("mesh-a", "accept")
    assert v1.vote_hash == v2.vote_hash


def test_reading_hash_binds_amendment():
    node = GovernanceNode(MESHES)
    amd = _amendment()
    votes = [
        _vote("mesh-a", "accept"),
        _vote("mesh-b", "accept"),
        _vote("mesh-c", "accept"),
    ]
    reading = node.deliberate(amd, votes, "2026-12-04T22:00:00Z")
    assert reading.amendment_hash == amd.amendment_hash
