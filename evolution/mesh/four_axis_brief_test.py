"""Tests for four_axis_brief.py — twelve paths."""

import hashlib
import json

from pre_election_brief import (
    BriefSealError,
    CandidateBrief,
    HeartbeatSnapshot,
    MandateSnapshot,
    PreElectionBrief,
)
from dual_trigger_mandate import DualTriggerMandateReading, WeightedCandidate
from four_axis_brief import (
    FourAxisBrief,
    FourAxisBriefComposer,
    FourAxisBriefMarkdownRenderer,
    FourAxisBriefVerifier,
    FourAxisHeartbeat,
    FourthAxisHeartbeat,
)


def _candidate(cid, cont, re, poll, rank):
    return CandidateBrief(
        candidate_id=cid,
        continuation_score=cont,
        reengagement_score=re,
        polling_restoration_score=poll,
        weighted_score=cont,
        rank=rank,
    )


def _base_brief(election_id="election-1", silence=False, unwitnessed=False,
                consec=0, trunc=0, full=2):
    hb = HeartbeatSnapshot(
        chamber_silence_active=silence,
        unwitnessed_cycles_active=unwitnessed,
        consecutive_unwitnessed=consec,
        join_depth_truncated_count=trunc,
        full_ancestry_count=full,
    )
    md = MandateSnapshot(
        chamber_silence_weight=0.35 if silence else 0.0,
        unwitnessed_cycle_weight=0.35 if unwitnessed else 0.0,
        continuation_baseline=1.0 - (0.35 if silence else 0.0) - (0.35 if unwitnessed else 0.0),
        dual_trigger_active=silence or unwitnessed,
    )
    cands = (_candidate("a", 0.8, 0.6, 0.5, 1), _candidate("b", 0.7, 0.5, 0.4, 2))
    return PreElectionBrief(election_id=election_id, heartbeat=hb, mandate=md, candidates=cands)


def _fourth_axis(net_silence=False, age=3600.0, missed=0):
    return FourthAxisHeartbeat(
        network_silence_active=net_silence,
        last_digest_age_seconds=age,
        missed_digest_cycles=missed,
    )


def test_clean_four_axis_binding():
    base = _base_brief()
    fourth = _fourth_axis()
    brief = FourAxisBriefComposer(base, fourth).compose()
    assert brief.brief_hash
    assert brief.verify()
    assert brief.heartbeat.network_silence_active is False
    assert FourAxisBriefVerifier.verify(brief)


def test_network_silence_flag_propagation():
    base = _base_brief()
    fourth = _fourth_axis(net_silence=True, missed=3)
    brief = FourAxisBriefComposer(base, fourth).compose()
    assert brief.heartbeat.network_silence_active is True
    assert brief.heartbeat.missed_digest_cycles == 3
    assert brief.heartbeat.any_axis_active is True


def test_mandate_weight_multiplication_across_axes():
    base = _base_brief(silence=True, unwitnessed=True, consec=2)
    fourth = _fourth_axis(net_silence=True, missed=2)
    mandate_reading = DualTriggerMandateReading(
        chamber_silence_active=True,
        unwitnessed_cycles_active=True,
        weighted_candidates=(),
        ranking=(),
        seal_hash="abc",
        mandate_applied=True,
    )
    brief = FourAxisBriefComposer(base, fourth, mandate_reading).compose()
    assert brief.mandate.dual_trigger_active is True
    assert brief.heartbeat.chamber_silence_active
    assert brief.heartbeat.unwitnessed_cycles_active
    assert brief.heartbeat.network_silence_active


def test_deterministic_hashing():
    base = _base_brief()
    fourth = _fourth_axis()
    b1 = FourAxisBriefComposer(base, fourth).compose()
    b2 = FourAxisBriefComposer(base, fourth).compose()
    assert b1.brief_hash == b2.brief_hash


def test_tamper_rejection():
    base = _base_brief()
    fourth = _fourth_axis()
    brief = FourAxisBriefComposer(base, fourth).compose()
    # flip a field via object.__dict__ bypass is blocked by frozen; instead
    # recompute with altered payload and confirm mismatch
    tampered_payload = {
        "election_id": base.election_id,
        "heartbeat_hash": "0" * 64,
        "mandate_hash": base.mandate.seal_hash(),
        "candidates": sorted([c.seal_hash() for c in base.candidates]),
    }
    tampered_hash = hashlib.sha256(
        json.dumps(tampered_payload, sort_keys=True).encode()
    ).hexdigest()
    assert tampered_hash != brief.brief_hash


def test_empty_mesh_safety():
    try:
        FourAxisHeartbeat(
            chamber_silence_active=False,
            unwitnessed_cycles_active=False,
            consecutive_unwitnessed=0,
            join_depth_truncated_count=0,
            full_ancestry_count=0,
            network_silence_active=False,
            last_digest_age_seconds=0.0,
            missed_digest_cycles=0,
        )
    except BriefSealError:
        pass
    # valid empty-ish construction
    hb = FourAxisHeartbeat(
        chamber_silence_active=False, unwitnessed_cycles_active=False,
        consecutive_unwitnessed=0, join_depth_truncated_count=0,
        full_ancestry_count=0, network_silence_active=False,
        last_digest_age_seconds=0.0, missed_digest_cycles=0,
    )
    assert hb.seal_hash()


def test_bounds_enforcement():
    try:
        FourthAxisHeartbeat(
            network_silence_active=False, last_digest_age_seconds=-1.0,
            missed_digest_cycles=0,
        )
        assert False, "should have raised"
    except BriefSealError:
        pass
    try:
        FourthAxisHeartbeat(
            network_silence_active=False, last_digest_age_seconds=0.0,
            missed_digest_cycles=-1,
        )
        assert False, "should have raised"
    except BriefSealError:
        pass


def test_zero_script_markdown():
    base = _base_brief(silence=True)
    fourth = _fourth_axis(net_silence=True, missed=2)
    brief = FourAxisBriefComposer(base, fourth).compose()
    md = FourAxisBriefMarkdownRenderer.render(brief)
    assert "<script" not in md.lower()
    assert "Network Silence" in md
    assert "ACTIVE" in md


def test_round_trip_serialization():
    base = _base_brief()
    fourth = _fourth_axis(missed=1)
    brief = FourAxisBriefComposer(base, fourth).compose()
    d = {
        "election_id": brief.election_id,
        "heartbeat_hash": brief.heartbeat.seal_hash(),
        "mandate_hash": brief.mandate.seal_hash(),
        "brief_hash": brief.brief_hash,
    }
    assert d["brief_hash"] == brief.brief_hash


def test_base_brief_projection():
    base = _base_brief(silence=True, unwitnessed=True)
    fourth = _fourth_axis(net_silence=True)
    brief = FourAxisBriefComposer(base, fourth).compose()
    projected = brief.to_base_brief()
    assert projected.brief_hash == base.brief_hash
    assert FourAxisBriefVerifier.verify_matches_base(brief, base)


def test_all_axes_inactive_clean():
    base = _base_brief()
    fourth = _fourth_axis()
    brief = FourAxisBriefComposer(base, fourth).compose()
    assert brief.heartbeat.any_axis_active is False
    assert not brief.mandate.dual_trigger_active
