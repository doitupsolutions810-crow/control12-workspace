"""Tests for the two-tier border module."""

import hashlib
import json

from two_tier_border import (
    BAND_FULL,
    BAND_STANDARD,
    BorderDecision,
    BorderMarkdownRenderer,
    BorderReading,
    BorderReview,
    CompositeTrust,
    REVIEW_THRESHOLD,
    ReviewVerdict,
    TrustInput,
    TwoTierBorder,
    TwoTierBorderVerifier,
    WeightBand,
)


SEALED_AT = "2026-12-04T21:15:00Z"


def _border():
    return TwoTierBorder(sealed_at=SEALED_AT)


def test_full_band_auto_admit():
    trust = TrustInput("mesh-a", replay_fidelity=1.0, cornered_ratio=0.0)
    reading = _border().admit(trust)
    assert reading.composite.weight_band == WeightBand.FULL
    assert reading.final_decision == BorderDecision.AUTO_ADMIT
    assert reading.review is None


def test_standard_band_auto_admit():
    trust = TrustInput("mesh-b", replay_fidelity=0.95, cornered_ratio=0.1)
    reading = _border().admit(trust)
    assert reading.composite.weight_band == WeightBand.STANDARD
    assert reading.final_decision == BorderDecision.AUTO_ADMIT


def test_below_threshold_requires_review():
    trust = TrustInput("mesh-c", replay_fidelity=0.8, cornered_ratio=0.3)
    # composite = 0.8 * 0.7 = 0.56, below REVIEW_THRESHOLD
    reading = _border().admit(trust)
    assert reading.composite.composite < REVIEW_THRESHOLD
    assert reading.final_decision == BorderDecision.CHAMBER_REVIEW
    assert reading.review is None


def test_approved_review_admits():
    trust = TrustInput("mesh-d", replay_fidelity=0.7, cornered_ratio=0.4)
    composite = _border().evaluate(trust)
    review = BorderReview(
        mesh_id="mesh-d",
        composite_hash=composite.payload_hash(),
        votes=(ReviewVerdict.APPROVED, ReviewVerdict.APPROVED, ReviewVerdict.REJECTED),
        rationale="Thin memory but willing votes; conditional admission.",
    )
    reading = _border().admit(trust, review=review)
    assert reading.final_decision == BorderDecision.AUTO_ADMIT
    assert reading.review is not None
    assert reading.review.approved


def test_rejected_review_blocks():
    trust = TrustInput("mesh-e", replay_fidelity=0.5, cornered_ratio=0.5)
    composite = _border().evaluate(trust)
    review = BorderReview(
        mesh_id="mesh-e",
        composite_hash=composite.payload_hash(),
        votes=(ReviewVerdict.REJECTED, ReviewVerdict.REJECTED, ReviewVerdict.ABSTAINED),
        rationale="Pressured ratification history; admission denied.",
    )
    reading = _border().admit(trust, review=review)
    assert reading.final_decision == BorderDecision.BLOCKED


def test_review_mesh_mismatch_rejects():
    trust = TrustInput("mesh-f", replay_fidelity=0.6, cornered_ratio=0.5)
    composite = _border().evaluate(trust)
    try:
        BorderReview(
            mesh_id="mesh-other",
            composite_hash=composite.payload_hash(),
            votes=(ReviewVerdict.APPROVED,) * 3,
            rationale="mismatch test",
        )
        # construction itself is fine; the mismatch is caught at admit
        _border().admit(trust, review=BorderReview(
            mesh_id="mesh-other",
            composite_hash=composite.payload_hash(),
            votes=(ReviewVerdict.APPROVED,) * 3,
            rationale="mismatch test",
        ))
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_review_hash_mismatch_rejects():
    trust = TrustInput("mesh-g", replay_fidelity=0.6, cornered_ratio=0.5)
    review = BorderReview(
        mesh_id="mesh-g",
        composite_hash="deadbeef",
        votes=(ReviewVerdict.APPROVED,) * 3,
        rationale="bad hash",
    )
    try:
        _border().admit(trust, review=review)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_deterministic_hash():
    trust = TrustInput("mesh-h", replay_fidelity=0.85, cornered_ratio=0.15)
    c1 = _border().evaluate(trust)
    c2 = _border().evaluate(trust)
    assert c1.payload_hash() == c2.payload_hash()


def test_verifier_accepts():
    trust = TrustInput("mesh-i", replay_fidelity=0.9, cornered_ratio=0.05)
    composite = _border().evaluate(trust)
    assert TwoTierBorderVerifier.verify_composite(
        composite, composite.payload_hash()
    )


def test_verifier_rejects_tamper():
    trust = TrustInput("mesh-j", replay_fidelity=0.9, cornered_ratio=0.05)
    composite = _border().evaluate(trust)
    assert not TwoTierBorderVerifier.verify_composite(composite, "0" * 64)


def test_markdown_no_scripts():
    trust = TrustInput("mesh-k", replay_fidelity=0.75, cornered_ratio=0.25)
    reading = _border().admit(trust)
    md = BorderMarkdownRenderer.render(reading)
    assert "<script" not in md
    assert reading.mesh_id in md


def test_reduced_band():
    trust = TrustInput("mesh-l", replay_fidelity=0.65, cornered_ratio=0.2)
    # composite = 0.65 * 0.8 = 0.52 -> reduced band, still below review threshold
    composite = _border().evaluate(trust)
    assert composite.weight_band == WeightBand.REDUCED
    assert composite.decision == BorderDecision.CHAMBER_REVIEW


def test_review_insufficient_voters():
    try:
        BorderReview(
            mesh_id="mesh-m",
            composite_hash="abc",
            votes=(ReviewVerdict.APPROVED, ReviewVerdict.APPROVED),
            rationale="too few voters",
        )
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_empty_mesh_id_rejects():
    try:
        TrustInput("", replay_fidelity=0.5, cornered_ratio=0.5)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_fidelity_bounds():
    try:
        TrustInput("mesh-n", replay_fidelity=1.5, cornered_ratio=0.0)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_cornered_bounds():
    try:
        TrustInput("mesh-o", replay_fidelity=0.5, cornered_ratio=-0.1)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_reading_hash_binds_review():
    trust = TrustInput("mesh-p", replay_fidelity=0.6, cornered_ratio=0.5)
    composite = _border().evaluate(trust)
    review = BorderReview(
        mesh_id="mesh-p",
        composite_hash=composite.payload_hash(),
        votes=(ReviewVerdict.APPROVED,) * 3,
        rationale="approved under pressure review",
    )
    reading = _border().admit(trust, review=review)
    h1 = reading.payload_hash()
    # mutate rationale and re-seal; hash must differ
    review2 = BorderReview(
        mesh_id="mesh-p",
        composite_hash=composite.payload_hash(),
        votes=(ReviewVerdict.APPROVED,) * 3,
        rationale="different rationale",
    )
    reading2 = BorderReading(
        mesh_id="mesh-p",
        composite=composite,
        review=review2,
        final_decision=BorderDecision.AUTO_ADMIT,
        sealed_at=SEALED_AT,
    )
    assert h1 != reading2.payload_hash()


def test_zero_fidelity_blocks():
    trust = TrustInput("mesh-q", replay_fidelity=0.0, cornered_ratio=0.0)
    composite = _border().evaluate(trust)
    assert composite.composite == 0.0
    assert composite.decision == BorderDecision.CHAMBER_REVIEW


if __name__ == "__main__":
    import traceback
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    for t in tests:
        try:
            t()
            passed += 1
            print(f"PASS {t.__name__}")
        except Exception:
            print(f"FAIL {t.__name__}")
            traceback.print_exc()
    print(f"{passed}/{len(tests)} passed")
