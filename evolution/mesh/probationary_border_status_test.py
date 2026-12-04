import hashlib
import json
import pytest

from probationary_border_status import (
    ReinstatementInput,
    ProbationaryBorderStatus,
    ProbationaryBorderStatusVerifier,
    ProbationMarkdownRenderer,
    ProbationConstructionError,
    PROBATION_TRUST_WEIGHT,
    FULL_STANDING_WEIGHT,
)


def _make_reinstatement(composite=0.8):
    return ReinstatementInput(
        mesh_id="mesh-alpha",
        reinstatement_receipt_hash="a" * 64,
        four_axis_composite=composite,
        generation_start_seal="seal-gen-0",
    )


def test_probation_active_half_weight():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    reading = status.evaluate(current_seal="seal-1", seals_since_reinstatement=0)
    assert reading.probation_active is True
    assert reading.trust_weight == PROBATION_TRUST_WEIGHT
    assert reading.weighted_composite == pytest.approx(0.8 * 0.5)


def test_full_standing_after_one_generation():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    reading = status.evaluate(current_seal="seal-1", seals_since_reinstatement=1)
    assert reading.probation_active is False
    assert reading.trust_weight == FULL_STANDING_WEIGHT
    assert reading.weighted_composite == pytest.approx(0.8)


def test_weighted_composite_math():
    r = _make_reinstatement(composite=0.6)
    status = ProbationaryBorderStatus(r)
    reading = status.evaluate(current_seal="seal-0", seals_since_reinstatement=0)
    assert reading.weighted_composite == pytest.approx(0.6 * 0.5)


def test_deterministic_hash():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    a = status.evaluate(current_seal="seal-x", seals_since_reinstatement=0)
    b = status.evaluate(current_seal="seal-x", seals_since_reinstatement=0)
    assert a.probation_hash == b.probation_hash


def test_hash_diverges_on_seal_change():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    a = status.evaluate(current_seal="seal-a", seals_since_reinstatement=0)
    b = status.evaluate(current_seal="seal-b", seals_since_reinstatement=0)
    assert a.probation_hash != b.probation_hash


def test_verifier_accepts_valid_reading():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    reading = status.evaluate(current_seal="seal-1", seals_since_reinstatement=0)
    assert ProbationaryBorderStatusVerifier.verify(reading) is True


def test_verifier_rejects_tampering():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    reading = status.evaluate(current_seal="seal-1", seals_since_reinstatement=0)
    tampered = reading.to_dict()
    tampered["four_axis_composite"] = 0.1
    from probationary_border_status import ProbationStatusReading
    bad = ProbationStatusReading(**tampered)
    assert ProbationaryBorderStatusVerifier.verify(bad) is False


def test_empty_mesh_id_rejected():
    with pytest.raises(ProbationConstructionError):
        ReinstatementInput(
            mesh_id="",
            reinstatement_receipt_hash="a" * 64,
            four_axis_composite=0.5,
            generation_start_seal="seal-0",
        )


def test_composite_out_of_bounds_rejected():
    with pytest.raises(ProbationConstructionError):
        ReinstatementInput(
            mesh_id="mesh-x",
            reinstatement_receipt_hash="a" * 64,
            four_axis_composite=1.5,
            generation_start_seal="seal-0",
        )


def test_negative_seals_rejected():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    with pytest.raises(ProbationConstructionError):
        status.evaluate(current_seal="seal-1", seals_since_reinstatement=-1)


def test_empty_current_seal_rejected():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    with pytest.raises(ProbationConstructionError):
        status.evaluate(current_seal="", seals_since_reinstatement=0)


def test_markdown_zero_script():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    reading = status.evaluate(current_seal="seal-1", seals_since_reinstatement=0)
    md = ProbationMarkdownRenderer.render(reading)
    assert "<script" not in md
    assert "mesh-alpha" in md
    assert "PROBATION ACTIVE" in md


def test_dict_round_trip():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    reading = status.evaluate(current_seal="seal-1", seals_since_reinstatement=0)
    from probationary_border_status import ProbationStatusReading
    restored = ProbationStatusReading(**reading.to_dict())
    assert restored.probation_hash == reading.probation_hash
    assert ProbationaryBorderStatusVerifier.verify(restored) is True


def test_generations_elapsed_tracking():
    r = _make_reinstatement()
    status = ProbationaryBorderStatus(r)
    reading = status.evaluate(current_seal="seal-5", seals_since_reinstatement=5)
    assert reading.generations_elapsed == 5
    assert reading.probation_active is False
