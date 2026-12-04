"""Tests for PreemptiveMigrationTrigger."""

from __future__ import annotations

import hashlib
import json

import pytest

from evolution.mesh.preemptive_migration_trigger import (
    ErosionSignalInput,
    GatewayOpenWindow,
    PreemptiveMigrationTrigger,
    PreemptiveMigrationTriggerBuilder,
    PreemptiveMigrationTriggerMarkdownRenderer,
    PreemptiveMigrationTriggerVerifier,
    TriggerSeverity,
    TriggerStatus,
)


def _signal(
    severity: str = "elevated",
    n_federations: int = 2,
    breach_rate: float = 0.6,
    pressure: float = 0.5,
) -> ErosionSignalInput:
    return ErosionSignalInput(
        signal_hash="abc123def456",
        severity=severity,
        affected_federation_ids=tuple(f"fed-{i}" for i in range(n_federations)),
        combined_breach_rate=breach_rate,
        systemic_pressure=pressure,
    )


def test_watch_severity_opens_24_hour_window():
    builder = PreemptiveMigrationTriggerBuilder()
    trigger = builder.build(_signal(severity="watch"), "trig-1")
    assert trigger.gateway_open_window.recommended_hours == 24
    assert trigger.severity == TriggerSeverity.WATCH


def test_elevated_severity_opens_72_hour_window():
    builder = PreemptiveMigrationTriggerBuilder()
    trigger = builder.build(_signal(severity="elevated"), "trig-2")
    assert trigger.gateway_open_window.recommended_hours == 72


def test_critical_severity_opens_168_hour_window():
    builder = PreemptiveMigrationTriggerBuilder()
    trigger = builder.build(_signal(severity="critical"), "trig-3")
    assert trigger.gateway_open_window.recommended_hours == 168


def test_single_federation_rejects():
    with pytest.raises(ValueError, match="at least two"):
        _signal(n_federations=1)


def test_duplicate_federation_ids_reject():
    with pytest.raises(ValueError, match="duplicate"):
        ErosionSignalInput(
            signal_hash="x",
            severity="watch",
            affected_federation_ids=("fed-0", "fed-0"),
            combined_breach_rate=0.1,
            systemic_pressure=0.1,
        )


def test_rate_bounds_enforced():
    with pytest.raises(ValueError, match="combined_breach_rate"):
        ErosionSignalInput(
            signal_hash="x",
            severity="watch",
            affected_federation_ids=("a", "b"),
            combined_breach_rate=1.5,
            systemic_pressure=0.1,
        )


def test_hash_deterministic_across_rebuilds():
    builder = PreemptiveMigrationTriggerBuilder()
    t1 = builder.build(_signal(), "trig-det")
    t2 = builder.build(_signal(), "trig-det")
    assert t1.composite_hash == t2.composite_hash


def test_hash_independent_of_federation_order():
    builder = PreemptiveMigrationTriggerBuilder()
    s1 = ErosionSignalInput(
        signal_hash="h", severity="elevated",
        affected_federation_ids=("fed-b", "fed-a"),
        combined_breach_rate=0.4, systemic_pressure=0.3,
    )
    s2 = ErosionSignalInput(
        signal_hash="h", severity="elevated",
        affected_federation_ids=("fed-a", "fed-b"),
        combined_breach_rate=0.4, systemic_pressure=0.3,
    )
    assert builder.build(s1, "t").composite_hash == builder.build(s2, "t").composite_hash


def test_verifier_accepts_valid_trigger():
    builder = PreemptiveMigrationTriggerBuilder()
    verifier = PreemptiveMigrationTriggerVerifier()
    trigger = builder.build(_signal(), "trig-v")
    assert verifier.verify(trigger) is True


def test_verifier_rejects_tampered_hash():
    builder = PreemptiveMigrationTriggerBuilder()
    verifier = PreemptiveMigrationTriggerVerifier()
    trigger = builder.build(_signal(), "trig-tamper")
    tampered = PreemptiveMigrationTrigger(
        trigger_id=trigger.trigger_id,
        erosion_signal_hash=trigger.erosion_signal_hash,
        severity=trigger.severity,
        affected_federation_ids=trigger.affected_federation_ids,
        gateway_open_window=trigger.gateway_open_window,
        status=trigger.status,
        composite_hash="0" * 64,
    )
    assert verifier.verify(tampered) is False


def test_markdown_renderer_zero_javascript():
    builder = PreemptiveMigrationTriggerBuilder()
    renderer = PreemptiveMigrationTriggerMarkdownRenderer()
    md = renderer.render(builder.build(_signal(), "trig-md"))
    assert "<script" not in md
    assert "Preemptive Migration Trigger" in md
    assert "fed-0" in md


def test_empty_signal_hash_rejects():
    with pytest.raises(ValueError, match="signal_hash"):
        ErosionSignalInput(
            signal_hash="",
            severity="watch",
            affected_federation_ids=("a", "b"),
            combined_breach_rate=0.1,
            systemic_pressure=0.1,
        )


def test_to_dict_round_trip():
    builder = PreemptiveMigrationTriggerBuilder()
    trigger = builder.build(_signal(), "trig-rt")
    d = trigger.to_dict()
    assert d["trigger_id"] == "trig-rt"
    assert d["severity"] == "elevated"
    assert d["composite_hash"] == trigger.composite_hash
