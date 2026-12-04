"""PreemptiveMigrationTrigger — opens the migration gateway before isolation curves steepen.

Reads a CrossFederationErosionSignal. When parallel existential or systemic breaches
fire across two or more allied meshes, the trigger drafts a PreemptiveMigrationTrigger
that recommends opening the composite-receipt gateway for the affected local-seal
federation. The trigger binds the erosion signal hash, severity, affected federation
IDs, and a recommended gateway-open window. Sealed and deterministic.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class TriggerSeverity(Enum):
    WATCH = "watch"
    ELEVATED = "elevated"
    CRITICAL = "critical"


class TriggerStatus(Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    EXPIRED = "expired"
    SUPERSEDED = "superseded"


@dataclass(frozen=True)
class ErosionSignalInput:
    signal_hash: str
    severity: str
    affected_federation_ids: tuple[str, ...]
    combined_breach_rate: float
    systemic_pressure: float

    def __post_init__(self) -> None:
        if not self.signal_hash:
            raise ValueError("signal_hash must be non-empty")
        if self.severity not in {s.value for s in TriggerSeverity}:
            raise ValueError(f"unknown severity: {self.severity}")
        if len(self.affected_federation_ids) < 2:
            raise ValueError("at least two affected federations required")
        if not (0.0 <= self.combined_breach_rate <= 1.0):
            raise ValueError("combined_breach_rate must be in [0, 1]")
        if not (0.0 <= self.systemic_pressure <= 1.0):
            raise ValueError("systemic_pressure must be in [0, 1]")
        if len(set(self.affected_federation_ids)) != len(self.affected_federation_ids):
            raise ValueError("duplicate federation IDs not allowed")


@dataclass(frozen=True)
class GatewayOpenWindow:
    recommended_hours: int
    rationale: str

    def __post_init__(self) -> None:
        if self.recommended_hours <= 0:
            raise ValueError("recommended_hours must be positive")


@dataclass(frozen=True)
class PreemptiveMigrationTrigger:
    trigger_id: str
    erosion_signal_hash: str
    severity: TriggerSeverity
    affected_federation_ids: tuple[str, ...]
    gateway_open_window: GatewayOpenWindow
    status: TriggerStatus
    composite_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "trigger_id": self.trigger_id,
            "erosion_signal_hash": self.erosion_signal_hash,
            "severity": self.severity.value,
            "affected_federation_ids": list(self.affected_federation_ids),
            "gateway_open_window_hours": self.gateway_open_window.recommended_hours,
            "gateway_rationale": self.gateway_open_window.rationale,
            "status": self.status.value,
            "composite_hash": self.composite_hash,
        }


class PreemptiveMigrationTriggerBuilder:
    """Builds a sealed trigger from an erosion signal input."""

    _WINDOW_HOURS = {
        TriggerSeverity.WATCH: 24,
        TriggerSeverity.ELEVATED: 72,
        TriggerSeverity.CRITICAL: 168,
    }
    _RATIONALE = {
        TriggerSeverity.WATCH: "Parallel breaches detected; open gateway for observation.",
        TriggerSeverity.ELEVATED: "Systemic pressure rising; open gateway to absorb draining nodes.",
        TriggerSeverity.CRITICAL: "Critical parallel erosion; open gateway immediately to prevent isolation.",
    }

    def build(self, signal: ErosionSignalInput, trigger_id: str) -> PreemptiveMigrationTrigger:
        severity = TriggerSeverity(signal.severity)
        window = GatewayOpenWindow(
            recommended_hours=self._WINDOW_HOURS[severity],
            rationale=self._RATIONALE[severity],
        )
        payload = {
            "trigger_id": trigger_id,
            "erosion_signal_hash": signal.signal_hash,
            "severity": severity.value,
            "affected_federation_ids": sorted(signal.affected_federation_ids),
            "gateway_open_window_hours": window.recommended_hours,
            "status": TriggerStatus.DRAFT.value,
        }
        composite_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return PreemptiveMigrationTrigger(
            trigger_id=trigger_id,
            erosion_signal_hash=signal.signal_hash,
            severity=severity,
            affected_federation_ids=signal.affected_federation_ids,
            gateway_open_window=window,
            status=TriggerStatus.DRAFT,
            composite_hash=composite_hash,
        )


class PreemptiveMigrationTriggerVerifier:
    """Verifies a trigger's composite hash recomputes from its fields."""

    def verify(self, trigger: PreemptiveMigrationTrigger) -> bool:
        payload = {
            "trigger_id": trigger.trigger_id,
            "erosion_signal_hash": trigger.erosion_signal_hash,
            "severity": trigger.severity.value,
            "affected_federation_ids": sorted(trigger.affected_federation_ids),
            "gateway_open_window_hours": trigger.gateway_open_window.recommended_hours,
            "status": trigger.status.value,
        }
        expected = hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return expected == trigger.composite_hash


class PreemptiveMigrationTriggerMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the audit page."""

    def render(self, trigger: PreemptiveMigrationTrigger) -> str:
        lines = [
            "# Preemptive Migration Trigger",
            "",
            f"- **Trigger ID:** {trigger.trigger_id}",
            f"- **Severity:** {trigger.severity.value}",
            f"- **Status:** {trigger.status.value}",
            f"- **Erosion Signal Hash:** {trigger.erosion_signal_hash[:16]}...",
            f"- **Affected Federations:** {', '.join(trigger.affected_federation_ids)}",
            f"- **Gateway Open Window:** {trigger.gateway_open_window.recommended_hours} hours",
            f"- **Rationale:** {trigger.gateway_open_window.rationale}",
            f"- **Composite Hash:** {trigger.composite_hash[:16]}...",
        ]
        return "\n".join(lines)
