"""Tests for silence-triggered steward mandate weighting."""

import hashlib
import json

from silence_triggered_mandate import (
    SilenceFlag,
    SilenceTriggeredMandate,
    SilenceMandateVerifier,
    StewardCandidate,
    WeightedRanking,
)


def _candidate(cid: str, mandate: float, re: float, cont: float) -> StewardCandidate:
    return StewardCandidate(
        candidate_id=cid,
        mandate_score=mandate,
        re_engagement_score=re,
        continuation_score=cont,
    )


def test_active_silence_flag_boosts_re_engagement_candidates():
    flag = SilenceFlag(
        gap_duration=12.0, median_gap=4.0, sealed_at="2026-12-04T20:00:00Z", generation=5
    )
    mandate = SilenceTriggeredMandate(silence_flag=flag)
    candidates = [
        _candidate("A", 0.8, 0.2, 0.9),   # high continuation, low re-engagement
        _candidate("B", 0.8, 0.9, 0.2),   # high re-engagement, low continuation
    ]
    rankings = mandate.rank_candidates(candidates, current_generation=5)
    # B should rank first because silence bonus favors re-engagement
    assert rankings[0].candidate_id == "B"
    assert rankings[0].silence_bonus > 0
    assert rankings[1].candidate_id == "A"
    assert rankings[1].silence_bonus == 0.0
    print("PASS: active silence flag boosts re-engagement candidates")


def test_no_flag_leaves_ranking_untouched():
    mandate = SilenceTriggeredMandate(silence_flag=None)
    candidates = [
        _candidate("A", 0.9, 0.1, 0.8),
        _candidate("B", 0.7, 0.9, 0.3),
    ]
    rankings = mandate.rank_candidates(candidates, current_generation=5)
    # A has higher base score; no bonus applied
    assert rankings[0].candidate_id == "A"
    assert all(r.silence_bonus == 0.0 for r in rankings)
    print("PASS: no flag leaves ranking untouched")


def test_stale_flag_expires_after_one_generation():
    flag = SilenceFlag(
        gap_duration=12.0, median_gap=4.0, sealed_at="2026-12-04T20:00:00Z", generation=5
    )
    mandate = SilenceTriggeredMandate(silence_flag=flag)
    candidates = [
        _candidate("A", 0.8, 0.2, 0.9),
        _candidate("B", 0.8, 0.9, 0.2),
    ]
    # Flag sealed at generation 5; current generation 7 -> expired
    rankings = mandate.rank_candidates(candidates, current_generation=7)
    assert mandate.is_flag_expired(7)
    assert all(r.silence_bonus == 0.0 for r in rankings)
    assert rankings[0].candidate_id == "A"  # back to base ranking
    print("PASS: stale flag expires after one generation")


def test_verifier_accepts_valid_ranking():
    flag = SilenceFlag(
        gap_duration=10.0, median_gap=3.0, sealed_at="2026-12-04T21:00:00Z", generation=3
    )
    mandate = SilenceTriggeredMandate(silence_flag=flag)
    candidates = [
        _candidate("X", 0.6, 0.8, 0.4),
        _candidate("Y", 0.6, 0.3, 0.7),
    ]
    rankings = mandate.rank_candidates(candidates, current_generation=3)
    assert SilenceMandateVerifier.verify(rankings, candidates, mandate, 3)
    print("PASS: verifier accepts valid ranking")


def test_verifier_rejects_tampered_ranking():
    flag = SilenceFlag(
        gap_duration=10.0, median_gap=3.0, sealed_at="2026-12-04T21:00:00Z", generation=3
    )
    mandate = SilenceTriggeredMandate(silence_flag=flag)
    candidates = [
        _candidate("X", 0.6, 0.8, 0.4),
        _candidate("Y", 0.6, 0.3, 0.7),
    ]
    rankings = mandate.rank_candidates(candidates, current_generation=3)
    # Tamper: swap ranks
    tampered = [
        WeightedRanking(rankings[1].candidate_id, rankings[1].base_score,
                      rankings[1].silence_bonus, rankings[1].final_score, 1),
        WeightedRanking(rankings[0].candidate_id, rankings[0].base_score,
                       rankings[0].silence_bonus, rankings[0].final_score, 2),
    ]
    assert not SilenceMandateVerifier.verify(tampered, candidates, mandate, 3)
    print("PASS: verifier rejects tampered ranking")


def test_seal_is_deterministic():
    flag = SilenceFlag(
        gap_duration=8.0, median_gap=2.0, sealed_at="2026-12-04T22:00:00Z", generation=1
    )
    m1 = SilenceTriggeredMandate(silence_flag=flag)
    m2 = SilenceTriggeredMandate(silence_flag=flag)
    assert m1.seal() == m2.seal()
    print("PASS: seal is deterministic")


def test_empty_candidate_pool_returns_empty():
    mandate = SilenceTriggeredMandate(silence_flag=None)
    assert mandate.rank_candidates([], current_generation=1) == []
    print("PASS: empty candidate pool returns empty")


if __name__ == "__main__":
    test_active_silence_flag_boosts_re_engagement_candidates()
    test_no_flag_leaves_ranking_untouched()
    test_stale_flag_expires_after_one_generation()
    test_verifier_accepts_valid_ranking()
    test_verifier_rejects_tampered_ranking()
    test_seal_is_deterministic()
    test_empty_candidate_pool_returns_empty()
    print("ALL SEVEN TESTS GREEN")
