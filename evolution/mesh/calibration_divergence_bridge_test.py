"""Tests for calibration_divergence_bridge."""

import hashlib
import json

from evolution.mesh.calibration_divergence_bridge import (
    BridgeSignal,
    CalibrationDivergenceBridge,
    CalibrationDivergenceBridgeBuilder,
    CalibrationDivergenceBridgeMarkdown,
    CalibrationDivergenceBridgeVerifier,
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


def test_safe_seal_produces_no_signal():
    builder = CalibrationDivergenceBridgeBuilder()
    bridge = builder.build([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.75, 5, "t1")])
    assert bridge.signals == ()
    assert bridge.composite_weight == 0.0


def test_near_miss_existential_fires_with_full_weight():
    builder = CalibrationDivergenceBridgeBuilder()
    bridge = builder.build([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1")])
    assert len(bridge.signals) == 1
    s = bridge.signals[0]
    assert s.proximity == FloorProximity.NEAR_MISS
    assert s.weight == 1.0
    assert bridge.composite_weight == 1.0


def test_breach_systemic_gets_escalated_weight():
    builder = CalibrationDivergenceBridgeBuilder()
    bridge = builder.build([_seal(CrisisClass.SYSTEMIC, 0.50, 0.30, 3, "t1")])
    s = bridge.signals[0]
    assert s.proximity == FloorProximity.BREACH
    assert s.weight == 1.125  # 0.75 * 1.5


def test_advisory_near_miss_carries_low_weight():
    builder = CalibrationDivergenceBridgeBuilder()
    bridge = builder.build([_seal(CrisisClass.ADVISORY, 0.15, 0.10, 2, "t1")])
    assert bridge.signals[0].weight == 0.15


def test_composite_sums_multiple_signals():
    builder = CalibrationDivergenceBridgeBuilder()
    bridge = builder.build([
        _seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1"),
        _seal(CrisisClass.ROUTINE, 0.30, 0.25, 3, "t2"),
    ])
    assert bridge.composite_weight == 1.4  # 1.0 + 0.4


def test_seal_is_deterministic():
    builder = CalibrationDivergenceBridgeBuilder()
    seals = [
        _seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1"),
        _seal(CrisisClass.SYSTEMIC, 0.50, 0.30, 3, "t2"),
    ]
    b1 = builder.build(seals)
    b2 = builder.build(list(reversed(seals)))
    assert b1.bridge_hash == b2.bridge_hash


def test_verifier_accepts_valid_bridge():
    builder = CalibrationDivergenceBridgeBuilder()
    verifier = CalibrationDivergenceBridgeVerifier()
    bridge = builder.build([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1")])
    assert verifier.verify(bridge) is True


def test_verifier_rejects_tampered_hash():
    builder = CalibrationDivergenceBridgeBuilder()
    verifier = CalibrationDivergenceBridgeVerifier()
    bridge = builder.build([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1")])
    tampered = CalibrationDivergenceBridge(
        signals=bridge.signals,
        composite_weight=bridge.composite_weight,
        bridge_hash="0" * 64,
    )
    assert verifier.verify(tampered) is False


def test_markdown_renderer_has_no_scripts():
    builder = CalibrationDivergenceBridgeBuilder()
    renderer = CalibrationDivergenceBridgeMarkdown()
    bridge = builder.build([_seal(CrisisClass.EXISTENTIAL, 0.60, 0.55, 4, "t1")])
    md = renderer.render(bridge)
    assert "<script" not in md
    assert "Composite weight" in md
    assert "existential" in md
