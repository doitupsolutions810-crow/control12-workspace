import hashlib
import json
from promotion_seal import (
    ProbationRecord, PromotionSeal, PromotionSealBinder,
    PromotionSealVerifier,
)


def make_probation(node_id="node-alpha", fitness=0.82, witness=0.9,
                   climate=0.75, days=30, sealed_at="2026-12-04T19:40:00Z"):
    return ProbationRecord(
        node_id=node_id,
        fitness_contribution=fitness,
        witness_compliance=witness,
        climate_alignment=climate,
        days_served=days,
        sealed_at=sealed_at,
    )


def test_clean_promotion_seal():
    binder = PromotionSealBinder(quorum_threshold=3)
    probation = make_probation()
    seal = binder.bind(probation, "promote", 4, "2026-12-04T19:45:00Z")
    assert seal is not None
    assert seal.chamber_verdict == "promote"
    assert seal.ratification_quorum == 4
    assert PromotionSealVerifier.verify(seal)
    assert "fitness_contribution" in seal.probation_appendix
    print("test_clean_promotion_seal passed")


def test_below_quorum_rejects():
    binder = PromotionSealBinder(quorum_threshold=3)
    probation = make_probation()
    seal = binder.bind(probation, "promote", 2, "2026-12-04T19:45:00Z")
    assert seal is None
    print("test_below_quorum_rejects passed")


def test_invalid_verdict_rejects():
    binder = PromotionSealBinder(quorum_threshold=3)
    probation = make_probation()
    seal = binder.bind(probation, "abstain", 5, "2026-12-04T19:45:00Z")
    assert seal is None
    print("test_invalid_verdict_rejects passed")


def test_appendix_integrity():
    binder = PromotionSealBinder(quorum_threshold=3)
    probation = make_probation()
    seal = binder.bind(probation, "promote", 3, "2026-12-04T19:45:00Z")
    assert PromotionSealVerifier.appendix_matches(seal, probation)
    tampered = make_probation(fitness=0.1)
    assert not PromotionSealVerifier.appendix_matches(seal, tampered)
    print("test_appendix_integrity passed")


def test_deterministic_seal_hash():
    binder = PromotionSealBinder(quorum_threshold=3)
    probation = make_probation()
    s1 = binder.bind(probation, "promote", 3, "2026-12-04T19:45:00Z")
    binder2 = PromotionSealBinder(quorum_threshold=3)
    s2 = binder2.bind(probation, "promote", 3, "2026-12-04T19:45:00Z")
    assert s1.seal_hash == s2.seal_hash
    print("test_deterministic_seal_hash passed")


def test_latest_seal_query():
    binder = PromotionSealBinder(quorum_threshold=3)
    p1 = make_probation(sealed_at="2026-12-04T19:45:00Z")
    p2 = make_probation(sealed_at="2026-12-04T20:00:00Z")
    binder.bind(p1, "promote", 3, "2026-12-04T19:45:00Z")
    binder.bind(p2, "reject", 3, "2026-12-04T20:00:00Z")
    latest = binder.latest_for("node-alpha")
    assert latest.chamber_verdict == "reject"
    assert latest.sealed_at == "2026-12-04T20:00:00Z"
    print("test_latest_seal_query passed")


if __name__ == "__main__":
    test_clean_promotion_seal()
    test_below_quorum_rejects()
    test_invalid_verdict_rejects()
    test_appendix_integrity()
    test_deterministic_seal_hash()
    test_latest_seal_query()
    print("6 of 6 passed")
