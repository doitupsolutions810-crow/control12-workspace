"""Tests for gateway-opening ratification path."""

import hashlib
import json

from gateway_opening_ratification import (
    ChamberVote,
    GatewayOpeningProposal,
    GatewayOpeningRatificationVerifier,
    GatewayOpeningRatifier,
    RatificationStatus,
    RatificationVerdict,
    render_ratification_markdown,
)


PROPOSAL = GatewayOpeningProposal(
    proposal_id="prop-001",
    erosion_signal_hash="abc123def456",
    severity="elevated",
    gateway_window_hours=72,
    federation_id="fed-alpha",
    proposed_at="2026-12-04T21:00:00Z",
)


def _vote(voter_id: str, verdict: RatificationVerdict) -> ChamberVote:
    return ChamberVote(
        voter_id=voter_id,
        verdict=verdict,
        rationale_hash=hashlib.sha256(voter_id.encode()).hexdigest(),
    )


def test_accept_with_quorum():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s2", RatificationVerdict.ACCEPT),
        _vote("s3", RatificationVerdict.REJECT),
    ]
    reading = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    assert reading.status == RatificationStatus.ACCEPTED
    assert reading.quorum_met is True
    assert reading.accept_count == 2


def test_reject_majority():
    votes = [
        _vote("s1", RatificationVerdict.REJECT),
        _vote("s2", RatificationVerdict.REJECT),
        _vote("s3", RatificationVerdict.ACCEPT),
    ]
    reading = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    assert reading.status == RatificationStatus.REJECTED
    assert reading.reject_count == 2


def test_quorum_not_met():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s2", RatificationVerdict.ABSTAIN),
        _vote("s3", RatificationVerdict.ABSTAIN),
    ]
    reading = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    assert reading.quorum_met is False
    assert reading.status == RatificationStatus.REJECTED


def test_insufficient_voters_rejected():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s2", RatificationVerdict.ACCEPT),
    ]
    try:
        GatewayOpeningRatifier(min_voters=3).ratify(PROPOSAL, votes)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_duplicate_voter_rejected():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s1", RatificationVerdict.REJECT),
        _vote("s3", RatificationVerdict.ACCEPT),
    ]
    try:
        GatewayOpeningRatifier().ratify(PROPOSAL, votes)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_deterministic_hash():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s2", RatificationVerdict.ACCEPT),
        _vote("s3", RatificationVerdict.ACCEPT),
    ]
    r1 = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    r2 = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    assert r1.reading_hash == r2.reading_hash


def test_verifier_accepts_valid():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s2", RatificationVerdict.ACCEPT),
        _vote("s3", RatificationVerdict.REJECT),
    ]
    reading = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    assert GatewayOpeningRatificationVerifier().verify(PROPOSAL, reading) is True


def test_verifier_rejects_tampered():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s2", RatificationVerdict.ACCEPT),
        _vote("s3", RatificationVerdict.ACCEPT),
    ]
    reading = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    tampered = RatificationReading(
        proposal_id=reading.proposal_id,
        status=reading.status,
        accept_count=reading accept_count if False else 99,
        reject_count=reading.reject_count,
        abstain_count=reading.abstain_count,
        quorum_met=reading.quorum_met,
        reading_hash=reading.reading_hash,
        votes=reading.votes,
    )
    assert GatewayOpeningRatificationVerifier().verify(PROPOSAL, tampered) is False


def test_abstention_counted():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s2", RatificationVerdict.ABSTAIN),
        _vote("s3", RatificationVerdict.ACCEPT),
        _vote("s4", RatificationVerdict.ABSTAIN),
    ]
    reading = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    assert reading.abstain_count == 2
    assert reading.status == RatificationStatus.ACCEPTED


def test_markdown_renderer_no_scripts():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s2", RatificationVerdict.REJECT),
        _vote("s3", RatificationVerdict.ACCEPT),
    ]
    reading = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    md = render_ratification_markdown(reading)
    assert "<script" not in md
    assert "Proposal" in md
    assert "s1" in md
    assert reading.status.value in md


def test_to_dict_round_trip():
    votes = [
        _vote("s1", RatificationVerdict.ACCEPT),
        _vote("s2", RatificationVerdict.ACCEPT),
        _vote("s3", RatificationVerdict.ACCEPT),
    ]
    reading = GatewayOpeningRatifier().ratify(PROPOSAL, votes)
    d = reading.to_dict()
    assert d["proposal_id"] == "prop-001"
    assert d["status"] == "accepted"
    assert len(d["votes"]) == 3
    json.dumps(d)  # must be serializable
