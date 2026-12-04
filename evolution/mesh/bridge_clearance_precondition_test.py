"""Tests for bridge_clearance_precondition."""

import hashlib
import json

from evolution.mesh.bridge_clearance_precondition import (
    BridgeClearanceMarkdown,
    BridgeClearancePrecondition,
    BridgeClearancePreconditionVerifier,
    ClearanceStatus,
)
from evolution.mesh.calibration_divergence_bridge import (
    CalibrationDivergenceBridgeBuilder,
    CalibrationSeal,
    CrisisClass,
    FloorProximity,
)


def _seal(crisis_class, floor, current, voters, tag):
    payload = json.dumps({"c": crisis_class.value, "f": floor, "w": current, "v": voters}, sort_keys=True)
    return CalibrationSeal(
        crisis_class=crisis_class,
        floor_value=floor,
        current_lived_weight=current,
        voter_count=voters,
        seal_hash=hashlib.sha256(payload.encode()).hexdigest(),
    )


def _bridge(seals):
    return CalibrationDivergenceBridgeBuilder().build(seals)


def test_existential_breach_blocks():
    bridge = _bridge([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.40, 4, "t1")])
    reading = BridgeClearancePrecondition().evaluate(CrisisClass.EXISTENTIAL, bridge)
    assert reading.status == ClearanceStatus.BLOCKED
    assert reading.breach_count == 1


def test_existential_near_miss_warns_but_does_not_block():
    bridge = _bridge([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1")])
    reading = BridgeClearancePrecondition().evaluate(CrisisClass.EXISTENTIAL, bridge)
    assert reading.status == ClearanceStatus.WARNING
    assert reading.near_miss_count == 1
    assert reading.breach_count == 0


def test_safe_existential_clears():
    bridge = _bridge([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.75, 5, "t1")])
    reading = BridgeClearancePrecondition().evaluate(CrisisClass.EXISTENTIAL, bridge)
    assert reading.status == ClearanceStatus.CLEAR
    assert reading.breach_count == 0
    assert reading.near_miss_count == 0


def test_systemic_breach_blocks():
    bridge = _bridge([_seal(CrisisClass.SYSTEMIC, 0.50, 0.30, 3, "t1")])
    reading = BridgeClearancePrecondition().evaluate(CrisisClass.SYSTEMIC, bridge)
    assert reading.status == ClearanceStatus.BLOCKED


def test_advisory_breach_does_not_block_existential_evaluation():
    bridge = _bridge([
        _seal(CrisisClass.ADVISORY, 0.15, 0.05, 2, "t1"),
        _seal(CrisisClass.EXISTENTIAL, 0.60, 0.75, 5, "t2"),
    ])
    reading = BridgeClearancePrecondition().evaluate(CrisisClass.EXISTENTIAL, bridge)
    assert reading.status == ClearanceStatus.CLEAR


def test_reading_hash_is_deterministic():
    bridge = _bridge([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1")])
    r1 = BridgeClearancePrecondition().evaluate(CrisisClass.EXISTENTIAL, bridge)
    r2 = BridgeClearancePrecondition().evaluate(CrisisClass.EXISTENTIAL, bridge)
    assert r1.reading_hash == r2.reading_hash


def test_verifier_accepts_valid_reading():
    bridge = _bridge([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1")])
    reading = BridgeClearancePrecondition().evaluate(CrisisClass.EXISTENTIAL, bridge)
    assert BridgeClearancePreconditionVerifier().verify(reading, bridge) is True


def test_verifier_rejects_tampered_hash():
    bridge = _bridge([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1")])
    reading = BridgeClearancePrecondition().evaluate(CrisisClass.EXISTENTIAL, bridge)
    from evolution.mesh.bridge_clearance_precondition import BridgeClearanceReading
    tampered = BridgeClearanceReading(
        crisis_class=reading.crisis_class,
        status=reading.status,
        breach_count=reading.breach_count,
        near_miss_count=reading.near_miss_count,
        composite_weight=reading.composite_weight,
        reading_hash="0" * 64,
    )
    assert BridgeClearancePreconditionVerifier().verify(tampered, bridge) is False


def test_markdown_renderer_has_no_scripts():
    bridge = _bridge([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1")])
    reading = BridgeClearancePrecondition().evaluate(CrisisClass.EXISTENTIAL, bridge)
    md = BridgeClearanceMarkdown().render(reading)
    assert "<script" not in md
    assert "BLOCKED" in md or "WARNING" in md or "CLEAR" in md
    assert "existential" in md
