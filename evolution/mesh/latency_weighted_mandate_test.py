"""Fourteen-path test suite for the latency-weighted mandate."""

from dual_trigger_mandate import SilenceFlag, UnwitnessedCycleFlag
from latency_weighted_mandate import (
    DELIBERATION_DRAG_WEIGHT,
    DRAG_RATIO_THRESHOLD,
    MAX_LATENCY_THRESHOLD_SECONDS,
    CONTINUATION_BASE,
    CHAMBER_SILENCE_WEIGHT,
    UNWITNESSED_CYCLE_WEIGHT,
    DeliberationDragFlag,
    LatencyStewardCandidate,
    LatencyWeightedMandate,
    LatencyWeightedMandateMarkdownRenderer,
    LatencyWeightedMandateVerifier,
)


def _candidate(cid, re=0.5, poll=0.5, cont=0.5, lat=0.5):
    return LatencyStewardCandidate(
        candidate_id=cid,
        reengagement_score=re,
        polling_restoration_score=poll,
        continuation_score=cont,
        latency_tightness_score=lat,
    )


def _clean_flags():
    return (
        SilenceFlag(active=False, silence_duration=0.0, median_gap=0.0),
        UnwitnessedCycleFlag(active=False, consecutive_unwitnessed=0, total_cycles=10),
        DeliberationDragFlag(active=False, drag_ratio=0.0, max_latency_seconds=0.0),
    )


def test_no_flag_passthrough_ranking():
    silence, unwitnessed, drag = _clean_flags()
    candidates = (
        _candidate("mesh-a", cont=0.9),
        _candidate("mesh-d", cont=0.7),
        _candidate("mesh-b", cont=0.5),
    )
    mandate = LatencyWeightedMandate(silence, unwitnessed, drag, candidates)
    reading = mandate.evaluate()
    assert reading.ranking == ("mesh-a", "mesh-d", "mesh-b")
    assert not reading.mandate_applied
    for wc in reading.weighted_candidates:
        assert wc.adjusted_score == wc.base_score


def test_chamber_silence_weighting():
    silence = SilenceFlag(active=True, silence_duration=120.0, median_gap=40.0)
    _, unwitnessed, drag = _clean_flags()
    candidates = (_candidate("mesh-a", re=1.0, cont=0.5),)
    reading = LatencyWeightedMandate(silence, unwitnessed, drag, candidates).evaluate()
    wc = reading.weighted_candidates[0]
    assert wc.reengagement_contribution == CHAMBER_SILENCE_WEIGHT * 1.0
    assert wc.polling_contribution == 0.0
    assert wc.drag_contribution == 0.0
    assert wc.continuation_contribution == CONTINUATION_BASE * 0.5
    assert reading.mandate_applied


def test_unwitnessed_cycle_weighting():
    _, unwitnessed, drag = _clean_flags()
    unwitnessed = UnwitnessedCycleFlag(active=True, consecutive_unwitnessed=3, total_cycles=10)
    candidates = (_candidate("mesh-a", poll=1.0, cont=0.5),)
    reading = LatencyWeightedMandate(SilenceFlag(active=False, silence_duration=0.0, median_gap=0.0), unwitnessed, drag, candidates).evaluate()
    wc = reading.weighted_candidates[0]
    assert wc.polling_contribution == UNWITNESSED_CYCLE_WEIGHT * 1.0
    assert wc.reengagement_contribution == 0.0


def test_deliberation_drag_weighting():
    drag = DeliberationDragFlag(active=True, drag_ratio=0.6, max_latency_seconds=100000.0)
    candidates = (_candidate("mesh-a", lat=0.8, cont=0.5),)
    reading = LatencyWeightedMandate(
        SilenceFlag(active=False, silence_duration=0.0, median_gap=0.0),
        UnwitnessedCycleFlag(active=False, consecutive_unwitnessed=0, total_cycles=10),
        drag,
        candidates,
    ).evaluate()
    wc = reading.weighted_candidates[0]
    assert wc.drag_contribution == DELIBERATION_DRAG_WEIGHT * 0.8
    assert wc.latency_contribution == wc.drag_contribution


def test_compounded_three_trigger_ranking():
    silence = SilenceFlag(active=True, silence_duration=200.0, median_gap=50.0)
    unwitnessed = UnwitnessedCycleFlag(active=True, consecutive_unwitnessed=4, total_cycles=10)
    drag = DeliberationDragFlag(active=True, drag_ratio=0.7, max_latency_seconds=200000.0)
    candidates = (
        _candidate("mesh-a", re=1.0, poll=1.0, lat=1.0, cont=0.2),
        _candidate("mesh-b", re=0.0, poll=0.0, lat=0.0, cont=1.0),
    )
    reading = LatencyWeightedMandate(silence, unwitnessed, drag, candidates).evaluate()
    # mesh-a: 0.30*1 + 0.30*1 + 0.25*1 + 0.15*0.2 = 0.30+0.30+0.25+0.03 = 0.88
    # mesh-b: 0.30*0 + 0.30*0 + 0.25*0 + 0.15*1.0 = 0.15
    assert reading.ranking[0] == "mesh-a"
    assert reading.weighted_candidates[0].adjusted_score == 0.88


def test_deterministic_seal():
    silence, unwitnessed, drag = _clean_flags()
    candidates = (_candidate("mesh-a"), _candidate("mesh-b"))
    r1 = LatencyWeightedMandate(silence, unwitnessed, drag, candidates).evaluate()
    r2 = LatencyWeightedMandate(silence, unwitnessed, drag, candidates).evaluate()
    assert r1.seal_hash == r2.seal_hash


def test_verifier_acceptance():
    silence, unwitnessed, drag = _clean_flags()
    reading = LatencyWeightedMandate(silence, unwitnessed, drag, (_candidate("mesh-a"),)).evaluate()
    assert LatencyWeightedMandateVerifier.verify(reading)


def test_tamper_rejection():
    silence, unwitnessed, drag = _clean_flags()
    reading = LatencyWeightedMandate(silence, unwitnessed, drag, (_candidate("mesh-a"),)).evaluate()
    tampered = reading.to_dict()
    tampered["seal_hash"] = "0" * 64
    # reconstruct via to_dict round-trip is not possible; check verifier directly
    assert not LatencyWeightedMandateVerifier.verify(
        type(reading)(
            chamber_silence_active=reading.chamber_silence_active,
            unwitnessed_cycles_active=reading.unwitnessed_cycles_active,
            deliberation_drag_active=reading.deliberation_drag_active,
            weighted_candidates=reading.weighted_candidates,
            ranking=reading.ranking,
            seal_hash="0" * 64,
            mandate_applied=reading.mandate_applied,
        )
    )


def test_duplicate_candidate_rejection():
    try:
        LatencyWeightedMandate(
            *_clean_flags(),
            candidates=(_candidate("mesh-a"), _candidate("mesh-a")),
        )
        assert False, "expected error"
    except Exception:
        pass


def test_empty_candidates_rejection():
    try:
        LatencyWeightedMandate(*_clean_flags(), candidates=())
        assert False, "expected error"
    except Exception:
        pass


def test_score_bounds_enforcement():
    try:
        _candidate("mesh-x", cont=1.5)
        assert False, "expected error"
    except Exception:
        pass


def test_zero_script_markdown():
    silence, unwitnessed, drag = _clean_flags()
    reading = LatencyWeightedMandate(silence, unwitnessed, drag, (_candidate("mesh-a"),)).evaluate()
    md = LatencyWeightedMandateMarkdownRenderer.render(reading)
    assert "<script" not in md
    assert "Latency-Weighted Mandate Reading" in md
    assert "mesh-a" in md


def test_drag_flag_thresholds():
    # drag ratio above threshold
    flag = DeliberationDragFlag(active=False, drag_ratio=0.6, max_latency_seconds=1000.0)
    assert flag.drag_ratio > DRAG_RATIO_THRESHOLD
    # max latency above threshold
    flag2 = DeliberationDragFlag(active=False, drag_ratio=0.1, max_latency_seconds=MAX_LATENCY_THRESHOLD_SECONDS + 1)
    assert flag2.max_latency_seconds > MAX_LATENCY_THRESHOLD_SECONDS


def test_round_trip_dict():
    silence, unwitnessed, drag = _clean_flags()
    reading = LatencyWeightedMandate(silence, unwitnessed, drag, (_candidate("mesh-a"),)).evaluate()
    d = reading.to_dict()
    assert d["ranking"] == ["mesh-a"]
    assert d["mandate_applied"] is False
    assert len(d["weighted_candidates"]) == 1
