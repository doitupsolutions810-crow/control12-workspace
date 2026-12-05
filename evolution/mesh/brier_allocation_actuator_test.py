"""Tests for brier_allocation_actuator."""

import hashlib
import json

from evolution.mesh.brier_allocation_actuator import (
    AllocationAction,
    AllocationStance,
    BrierAllocationActuator,
    BrierAllocationActuatorMarkdown,
    BrierAllocationActuatorResult,
    BrierAllocationActuatorVerifier,
    BrierAllocationSignal,
    CalibrationLabel,
)


def _signal(pid, mult, label, stance, brier, evidence, novelty, ev):
    return BrierAllocationSignal(
        program_id=pid,
        funding_multiplier=mult,
        calibration_label=label,
        stance=stance,
        brier_mean=brier,
        evidence_count=evidence,
        novelty=novelty,
        ev_per_token_hour=ev,
    )


def test_well_calibrated_pursue_gets_lease_first():
    actuator = BrierAllocationActuator()
    result = actuator.allocate([
        _signal("p1", 1.25, CalibrationLabel.WELL_CALIBRATED, AllocationStance.PURSE, 0.05, 6, 1.0, 1.2),
    ])
    assert len(result.decisions) == 1
    d = result.decisions[0]
    assert d.action == AllocationAction.LEASE_FIRST
    assert d.priority > 50
    assert result.lease_first_count == 1


def test_overconfident_pursue_gets_adversarial_audit():
    actuator = BrierAllocationActuator()
    result = actuator.allocate([
        _signal("p2", 0.6, CalibrationLabel.OVERCONFIDENT, AllocationStance.PURSE, 0.30, 3, 0.9, 0.8),
    ])
    d = result.decisions[0]
    assert d.action == AllocationAction.ADVERSARIAL_AUDIT
    assert "forced refutation" in d.rationale
    assert result.adversarial_count == 1


def test_park_stance_gets_floor_priority():
    actuator = BrierAllocationActuator()
    result = actuator.allocate([
        _signal("p3", 0.5, CalibrationLabel.OVERCONFIDENT, AllocationStance.PARK, 0.40, 2, 0.6, 0.3),
    ])
    d = result.decisions[0]
    assert d.action == AllocationAction.PARKED
    assert d.priority == BrierAllocationActuator.PARK_FLOOR
    assert result.parked_count == 1


def test_underconfident_gets_standard_lease_with_boost():
    actuator = BrierAllocationActuator()
    result = actuator.allocate([
        _signal("p4", 0.85, CalibrationLabel.UNDERCONFIDENT, AllocationStance.REVISIT, 0.15, 4, 0.95, 0.9),
    ])
    d = result.decisions[0]
    assert d.action == AllocationAction.STANDARD_LEASE
    assert d.priority > 0


def test_composite_multiplier_averages_signals():
    actuator = BrierAllocationActuator()
    result = actuator.allocate([
        _signal("p1", 1.25, CalibrationLabel.WELL_CALIBRATED, AllocationStance.PURSE, 0.05, 6, 1.0, 1.2),
        _signal("p2", 0.6, CalibrationLabel.OVERCONFIDENT, AllocationStance.PURSE, 0.30, 3, 0.9, 0.8),
    ])
    assert result.composite_multiplier == 0.925  # (1.25 + 0.6) / 2


def test_allocation_is_deterministic():
    actuator = BrierAllocationActuator()
    signals = [
        _signal("p1", 1.25, CalibrationLabel.WELL_CALIBRATED, AllocationStance.PURSE, 0.05, 6, 1.0, 1.2),
        _signal("p2", 0.6, CalibrationLabel.OVERCONFIDENT, AllocationStance.PURSE, 0.30, 3, 0.9, 0.8),
    ]
    r1 = actuator.allocate(signals)
    r2 = actuator.allocate(list(reversed(signals)))
    # order differs but hash must match (sorted canonicalization)
    assert r1.actuator_hash == r2.actuator_hash


def test_verifier_accepts_valid_result():
    actuator = BrierAllocationActuator()
    verifier = BrierAllocationActuatorVerifier()
    result = actuator.allocate([
        _signal("p1", 1.25, CalibrationLabel.WELL_CALIBRATED, AllocationStance.PURSE, 0.05, 6, 1.0, 1.2),
    ])
    assert verifier.verify(result) is True


def test_verifier_rejects_tampered_hash():
    actuator = BrierAllocationActuator()
    verifier = BrierAllocationActuatorVerifier()
    result = actuator.allocate([
        _signal("p1", 1.25, CalibrationLabel.WELL_CALIBRATED, AllocationStance.PURSE, 0.05, 6, 1.0, 1.2),
    ])
    tampered = BrierAllocationActuatorResult(
        decisions=result.decisions,
        composite_multiplier=result.composite_multiplier,
        actuator_hash="0" * 64,
        lease_first_count=result.lease_first_count,
        adversarial_count=result.adversarial_count,
        parked_count=result.parked_count,
    )
    assert verifier.verify(tampered) is False


def test_markdown_renderer_has_no_scripts():
    actuator = BrierAllocationActuator()
    renderer = BrierAllocationActuatorMarkdown()
    result = actuator.allocate([
        _signal("p1", 1.25, CalibrationLabel.WELL_CALIBRATED, AllocationStance.PURSE, 0.05, 6, 1.0, 1.2),
    ])
    md = renderer.render(result)
    assert "<script" not in md
    assert "Composite multiplier" in md
    assert "lease_first" in md


def test_adversarial_audit_outranks_standard_lease():
    actuator = BrierAllocationActuator()
    result = actuator.allocate([
        _signal("p1", 1.25, CalibrationLabel.WELL_CALIBRATED, AllocationStance.PURSE, 0.05, 6, 1.0, 1.2),
        _signal("p2", 0.6, CalibrationLabel.OVERCONFIDENT, AllocationStance.PURSE, 0.30, 3, 0.9, 0.8),
    ])
    by_id = {d.program_id: d for d in result.decisions}
    assert by_id["p2"].priority > by_id["p1"].priority
