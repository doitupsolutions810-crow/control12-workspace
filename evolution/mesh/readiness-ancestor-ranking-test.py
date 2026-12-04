import time
import hashlib
import json

from readiness_ancestor_ranking import ReadinessRecord, AncestorRanking


def _make_record(tag, score, wf, cs, age_hours=1.0):
    return ReadinessRecord(
        genome_tag=tag,
        readiness_score=score,
        witness_freshness=wf,
        climate_score=cs,
        sealed_at=time.time() - age_hours * 3600,
    )


def test_high_readiness_ranks_first():
    ranking = AncestorRanking()
    ranking.add_record(_make_record("mesh-v1", 0.9, 0.95, 0.8))
    ranking.add_record(_make_record("mesh-v2", 0.6, 0.7, 0.5))
    ranked = ranking.rank()
    assert ranked[0][0] == "mesh-v1", ranked
    assert ranked[0][1] > ranked[1][1]
    print("PASS: high readiness ranks first")


def test_bonus_threshold_applies():
    ranking = AncestorRanking(bonus_threshold=0.85)
    ranking.add_record(_make_record("mesh-a", 0.9, 0.9, 0.9))
    ranking.add_record(_make_record("mesh-b", 0.84, 0.9, 0.9))
    ranked = ranking.rank()
    assert ranked[0][0] == "mesh-a"
    # mesh-a gets 0.1 bonus on top of decayed score
    assert ranked[0][1] > ranked[1][1] + 0.05
    print("PASS: bonus threshold applies to high scorers")


def test_time_decay_lowers_old_records():
    ranking = AncestorRanking(decay_half_life_hours=24.0)
    ranking.add_record(_make_record("mesh-old", 0.95, 0.95, 0.95, age_hours=48.0))
    ranking.add_record(_make_record("mesh-new", 0.8, 0.8, 0.8, age_hours=1.0))
    ranked = ranking.rank()
    # old record decayed by half twice -> 0.95 * 0.25 = 0.2375 + 0.1 bonus = 0.3375
    # new record: 0.8 * ~1.0 = 0.8
    assert ranked[0][0] == "mesh-new", ranked
    print("PASS: time decay lowers old records")


def test_tampered_record_rejected():
    rec = _make_record("mesh-x", 0.9, 0.9, 0.9)
    rec.readiness_score = 0.1  # tamper after hash
    ranking = AncestorRanking()
    try:
        ranking.add_record(rec)
        assert False, "should have raised"
    except ValueError as e:
        assert "verification" in str(e)
    print("PASS: tampered record rejected")


def test_preferred_ancestor_empty():
    ranking = AncestorRanking()
    assert ranking.preferred_ancestor() is None
    print("PASS: empty ranking returns None")


def test_seal_ranking_deterministic():
    ranking = AncestorRanking()
    ranking.add_record(_make_record("mesh-v1", 0.9, 0.95, 0.8))
    ranking.add_record(_make_record("mesh-v2", 0.6, 0.7, 0.5))
    now = time.time()
    s1 = ranking.seal_ranking(now)
    s2 = ranking.seal_ranking(now)
    assert s1 == s2
    assert len(s1) == 64
    print("PASS: seal ranking deterministic")


if __name__ == "__main__":
    test_high_readiness_ranks_first()
    test_bonus_threshold_applies()
    test_time_decay_lowers_old_records()
    test_tampered_record_rejected()
    test_preferred_ancestor_empty()
    test_seal_ranking_deterministic()
    print("ALL 6 TESTS PASSED")
