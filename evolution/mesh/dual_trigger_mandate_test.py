"""Tests for dual_trigger_mandate.py."""

import hashlib
import json

from dual_trigger_mandate import (
    CHAMBER_SILENCE_WEIGHT,
    UNWITNESSED_CYCLE_WEIGHT,
    CONTINUATION_BASE,
    DualTriggerMandateError,
    SilenceFlag,
    UnwitnessedCycleFlag,
    StewardCandidate,
    DualTriggerMandate,
    DualTriggerMandateVerifier,
    DualTriggerMandateMarkdownRenderer,
)


def _candidate(cid, re=0.5, poll=0.5, cont=0.5):
    return StewardCandidate(
        candidate_id=cid,
        reengagement_score=re,
        polling_restoration_score=poll,
        continuation_score=cont,
    )


def test_no_mandate_when_both_flags_inactive():
    mandate = DualTriggerMandate(
        SilenceFlag(active=False, silence_duration=0.0, median_gap=1.0),
        UnwitnessedCycleFlag(active=False, consecutive_unwitnessed=0, total_cycles=10),
        (_candidate("a", cont=0.8), _candidate("b", cont=0.6)),
    )
    reading = mandate.evaluate()
    assert reading.mandate_applied is False
    assert reading.ranking == ("a", "b")
    for wc in reading.weighted_candidates:
        assert wc.adjusted_score == wc.base_score
        assert wc.reengagement_contribution == 0.0
        assert wc.polling_contribution == 0.0


def test_chamber_silence_weights_reengagement():
    mandate = DualTriggerMandate(
        SilenceFlag(active=True, silence_duration=5.0, median_gap=2.0),
        UnwitnessedCycleFlag(active=False, consecutive_unwitnessed=0, total_cycles=10),
        (_candidate("a", re=1.0, cont=0.5), _candidate("b", re=0.0, cont=0.5)),
    )
    reading = mandate.evaluate()
    assert reading.mandate_applied is True
    a = reading.weighted_candidates[0]
    b = reading.weighted_candidates[1]
    assert a.reengagement_contribution == CHAMBER_SILENCE_WEIGHT * 1.0
    assert b.reengagement_contribution == 0.0
    assert a.adjusted_score > b.adjusted_score
    assert reading.ranking[0] == "a"


def test_unwitnessed_cycles_weight_polling_restoration():
    mandate = DualTriggerMandate(
        SilenceFlag(active=False, silence_duration=0.0, median_gap=1.0),
        UnwitnessedCycleFlag(active=True, consecutive_unwitnessed=3, total_cycles=10),
        (_candidate("a", poll=1.0, cont=0.5), _candidate("b", poll=0.0, cont=0.5)),
    )
    reading = mandate.evaluate()
    a = [wc for wc in reading.weighted_candidates if wc.candidate_id == "a"][0]
    assert a.polling_contribution == UNWITNESSED_CYCLE_WEIGHT * 1.0
    assert reading.ranking[0] == "a"


def test_both_triggers_compound():
    mandate = DualTriggerMandate(
        SilenceFlag(active=True, silence_duration=5.0, median_gap=2.0),
        UnwitnessedCycleFlag(active=True, consecutive_unwitnessed=3, total_cycles=10),
        (_candidate("a", re=1.0, poll=1.0, cont=0.2),
         _candidate("b", re=0.0, poll=0.0, cont=0.9)),
    )
    reading = mandate.evaluate()
    a = reading.weighted_candidates[0]
    expected_a = CHAMBER_SILENCE_WEIGHT * 1.0 + UNWITNESSED_CYCLE_WEIGHT * 1.0 + CONTINUATION_BASE * 0.2
    assert abs(a.adjusted_score - expected_a) < 1e-9
    b = reading.weighted_candidates[1]
    expected_b = CONTINUATION_BASE * 0.9
    assert abs(b.adjusted_score - expected_b) < 1e-9
    assert reading.ranking[0] == "a"


def test_deterministic_seal():
    args = (
        SilenceFlag(active=True, silence_duration=3.0, median_gap=1.0),
        UnwitnessedCycleFlag(active=True, consecutive_unwitnessed=2, total_cycles=8),
        (_candidate("x", re=0.7, poll=0.3, cont=0.4), _candidate("y", re=0.2, poll=0.8, cont=0.6)),
    )
    r1 = DualTriggerMandate(*args).evaluate()
    r2 = DualTriggerMandate(*args).evaluate()
    assert r1.seal_hash == r2.seal_hash


def test_verifier_accepts_valid():
    reading = DualTriggerMandate(
        SilenceFlag(active=True, silence_duration=2.0, median_gap=1.0),
        UnwitnessedCycleFlag(active=False, consecutive_unwitnessed=0, total_cycles=5),
        (_candidate("a"), _candidate("b")),
    ).evaluate()
    assert DualTriggerMandateVerifier.verify(reading) is True


def test_verifier_rejects_tampered():
    reading = DualTriggerMandate(
        SilenceFlag(active=True, silence_duration=2.0, median_gap=1.0),
        UnwitnessedCycleFlag(active=False, consecutive_unwitnessed=0, total_cycles=5),
        (_candidate("a"), _candidate("b")),
    ).evaluate()
    # Tamper the adjusted score inside the weighted candidate tuple is frozen;
    # instead tamper the seal hash directly via a mutated copy.
    from dataclasses import replace
    tampered = replace(reading, seal_hash="0" * 64)
    assert DualTriggerMandateVerifier.verify(tampered) is False


def test_duplicate_candidate_rejected():
    try:
        DualTriggerMandate(
            SilenceFlag(active=False, silence_duration=0.0, median_gap=1.0),
            UnwitnessedCycleFlag(active=False, consecutive_unwitnessed=0, total_cycles=5),
            (_candidate("a"), _candidate("a")),
        )
        assert False, "expected DualTriggerMandateError"
    except DualTriggerMandateError:
        pass


def test_empty_candidates_rejected():
    try:
        DualTriggerMandate(
            SilenceFlag(active=False, silence_duration=0.0, median_gap=1.0),
            UnwitnessedCycleFlag(active=False, consecutive_unwitnessed=0, total_cycles=5),
            tuple(),
        )
        assert False, "expected DualTriggerMandateError"
    except DualTriggerMandateError:
        pass


def test_score_bounds_rejected():
    try:
        _candidate("z", re=1.5)
        assert False, "expected DualTriggerMandateError"
    except DualTriggerMandateError:
        pass


def test_markdown_no_scripts():
    reading = DualTriggerMandate(
        SilenceFlag(active=True, silence_duration=2.0, median_gap=1.0),
        UnwitnessedCycleFlag(active=True, consecutive_unwitnessed=2, total_cycles=6),
        (_candidate("a"), _candidate("b")),
    ).evaluate()
    md = DualTriggerMandateMarkdownRenderer.render(reading)
    assert "<script" not in md
    assert "Dual-Trigger Mandate Reading" in md
    assert "a" in md and "b" in md


def test_flag_expiry_not_modeled_here():
    """The one-generation expiry lives in the caller; this module is stateless."""
    pass
