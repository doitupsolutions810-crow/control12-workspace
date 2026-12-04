import hashlib
import json
import pytest

from pre_election_brief import (
    BriefSealError,
    CandidateBrief,
    HeartbeatSnapshot,
    MandateSnapshot,
    PreElectionBrief,
    PreElectionBriefMarkdownRenderer,
    PreElectionBriefPublisher,
    PreElectionBriefVerifier,
)


def _heartbeat(silence=False, unwitnessed=False, consec=0, trunc=0, full=5):
    return HeartbeatSnapshot(
        chamber_silence_active=silence,
        unwitnessed_cycles_active=unwitnessed,
        consecutive_unwitnessed=consec,
        join_depth_truncated_count=trunc,
        full_ancestry_count=full,
    )


def _mandate(cs=0.0, uc=0.0, cont=1.0, dual=False):
    return MandateSnapshot(
        chamber_silence_weight=cs,
        unwitnessed_cycle_weight=uc,
        continuation_baseline=cont,
        dual_trigger_active=dual,
    )


def _candidate(cid, cont, re, poll, weighted, rank):
    return CandidateBrief(
        candidate_id=cid,
        continuation_score=cont,
        reengagement_score=re,
        polling_restoration_score=poll,
        weighted_score=weighted,
        rank=rank,
    )


def test_brief_seals_with_heartbeat_mandate_and_candidates():
    brief = PreElectionBrief(
        election_id="election-42",
        heartbeat=_heartbeat(silence=True, unwitnessed=True, consec=3, trunc=2),
        mandate=_mandate(cs=0.35, uc=0.35, cont=0.30, dual=True),
        candidates=(_candidate("alpha", 0.8, 0.9, 0.7, 0.82, 1), _candidate("beta", 0.6, 0.5, 0.4, 0.51, 2)),
    )
    assert brief.verify()
    assert len(brief.brief_hash) == 64


def test_empty_election_id_rejects():
    with pytest.raises(BriefSealError, match="election_id"):
        PreElectionBrief(election_id="", heartbeat=_heartbeat(), mandate=_mandate(), candidates=(_candidate("a", 1, 0, 0, 1, 1),))


def test_empty_candidates_rejects():
    with pytest.raises(BriefSealError, match="at least one candidate"):
        PreElectionBrief(election_id="e1", heartbeat=_heartbeat(), mandate=_mandate(), candidates=())


def test_duplicate_candidate_rejects():
    with pytest.raises(BriefSealError, match="duplicate"):
        PreElectionBrief(
            election_id="e1",
            heartbeat=_heartbeat(),
            mandate=_mandate(),
            candidates=(_candidate("a", 1, 0, 0, 1, 1), _candidate("a", 0.5, 0.5, 0.5, 0.5, 2)),
        )


def test_non_contiguous_ranks_reject():
    with pytest.raises(BriefSealError, match="ranks"):
        PreElectionBrief(
            election_id="e1",
            heartbeat=_heartbeat(),
            mandate=_mandate(),
            candidates=(_candidate("a", 1, 0, 0, 1, 1), _candidate("b", 0.5, 0.5, 0.5, 0.5, 3)),
        )


def test_negative_candidate_score_rejects():
    with pytest.raises(BriefSealError, match="non-negative"):
        _candidate("a", -1, 0, 0, 0, 1)


def test_mandate_weights_must_sum_to_one():
    with pytest.raises(BriefSealError, match="sum to 1.0"):
        _mandate(cs=0.5, uc=0.5, cont=0.5)


def test_negative_mandate_weight_rejects():
    with pytest.raises(BriefSealError, match="non-negative"):
        _mandate(cs=-0.1, uc=0.5, cont=0.6)


def test_deterministic_hash_across_rebuilds():
    args = dict(
        election_id="e1",
        heartbeat=_heartbeat(silence=True),
        mandate=_mandate(cs=0.35, uc=0.0, cont=0.65),
        candidates=(_candidate("a", 0.9, 0.8, 0.1, 0.75, 1),),
    )
    b1 = PreElectionBrief(**args)
    b2 = PreElectionBrief(**args)
    assert b1.brief_hash == b2.brief_hash


def test_hash_changes_when_candidate_score_changes():
    base = dict(election_id="e1", heartbeat=_heartbeat(), mandate=_mandate(), candidates=(_candidate("a", 0.9, 0.1, 0.1, 0.5, 1),))
    b1 = PreElectionBrief(**base)
    base["candidates"] = (_candidate("a", 0.1, 0.9, 0.1, 0.5, 1),)
    b2 = PreElectionBrief(**base)
    assert b1.brief_hash != b2.brief_hash


def test_verifier_accepts_valid_brief():
    brief = PreElectionBrief(election_id="e1", heartbeat=_heartbeat(), mandate=_mandate(), candidates=(_candidate("a", 1, 0, 0, 1, 1),))
    assert PreElectionBriefVerifier.verify(brief, brief.brief_hash)


def test_verifier_rejects_tampered_hash():
    brief = PreElectionBrief(election_id="e1", heartbeat=_heartbeat(), mandate=_mandate(), candidates=(_candidate("a", 1, 0, 0, 1, 1),))
    assert not PreElectionBriefVerifier.verify(brief, "0" * 64)


def test_publisher_binds_all_axes():
    brief = PreElectionBrief(
        election_id="e7",
        heartbeat=_heartbeat(silence=True, unwitnessed=True, consec=2, trunc=1, full=4),
        mandate=_mandate(cs=0.35, uc=0.35, cont=0.30, dual=True),
        candidates=(_candidate("x", 0.7, 0.9, 0.8, 0.83, 1), _candidate("y", 0.8, 0.6, 0.5, 0.62, 2)),
    )
    pub = PreElectionBriefPublisher(brief).publish()
    assert pub["election_id"] == "e7"
    assert pub["brief_hash"] == brief.brief_hash
    assert pub["chamber_silence_active"] is True
    assert pub["unwitnessed_cycles_active"] is True
    assert pub["dual_trigger_active"] is True
    assert pub["top_candidate"] == "x"
    assert pub["candidate_count"] == 2


def test_verifier_publication_round_trip():
    brief = PreElectionBrief(election_id="e1", heartbeat=_heartbeat(silence=True), mandate=_mandate(cs=0.35, uc=0.0, cont=0.65), candidates=(_candidate("a", 0.9, 0.8, 0.2, 0.7, 1),))
    pub = PreElectionBriefPublisher(brief).publish()
    assert PreElectionBriefVerifier.verify_publication(pub, brief)


def test_verifier_publication_rejects_mismatched_election():
    brief = PreElectionBrief(election_id="e1", heartbeat=_heartbeat(), mandate=_mandate(), candidates=(_candidate("a", 1, 0, 0, 1, 1),))
    pub = dict(PreElectionBriefPublisher(brief).publish())
    pub["election_id"] = "e2"
    assert not PreElectionBriefVerifier.verify_publication(pub, brief)


def test_markdown_renders_all_sections_no_scripts():
    brief = PreElectionBrief(
        election_id="e1",
        heartbeat=_heartbeat(silence=True, unwitnessed=True, consec=4, trunc=3, full=2),
        mandate=_mandate(cs=0.35, uc=0.35, cont=0.30, dual=True),
        candidates=(_candidate("lead", 0.6, 0.9, 0.8, 0.81, 1), _candidate("second", 0.9, 0.5, 0.4, 0.58, 2)),
    )
    md = PreElectionBriefMarkdownRenderer.render(brief)
    assert "<script" not in md
    assert "Heartbeat Snapshot" in md
    assert "Mandate Weights" in md
    assert "Candidate Rankings" in md
    assert "lead" in md and "second" in md
    assert brief.brief_hash in md
    assert "ACTIVE" in md


def test_markdown_clean_when_no_triggers():
    brief = PreElectionBrief(election_id="e1", heartbeat=_heartbeat(), mandate=_mandate(), candidates=(_candidate("a", 1, 0, 0, 1, 1),))
    md = PreElectionBriefMarkdownRenderer.render(brief)
    assert "clear" in md
    assert "no" in md  # dual trigger: no
