"""Brier-allocation actuator: wires calibration multipliers into agenda priority.

Closes the self-allocation loop. Reads Brier funding multipliers and calibration
labels from the calibrated-portfolio side, converts them into agenda-priority
boosts, and parks or adversarially-flags overconfident programs. Every
allocation decision is hash-chained and verifiable, matching the bridge pattern.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class CalibrationLabel(str, Enum):
    WELL_CALIBRATED = "well-calibrated"
    UNDERCONFIDENT = "underconfident"
    OVERCONFIDENT = "overconfident"


class AllocationStance(str, Enum):
    PURSUE = "pursue"
    REVISIT = "revisit"
    PARK = "park"


class AllocationAction(str, Enum):
    LEASE_FIRST = "lease_first"
    STANDARD_LEASE = "standard_lease"
    PARKED = "parked"
    ADVERSARIAL_AUDIT = "adversarial_audit"


@dataclass(frozen=True)
class BrierAllocationSignal:
    program_id: str
    funding_multiplier: float
    calibration_label: CalibrationLabel
    stance: AllocationStance
    brier_mean: Optional[float]
    evidence_count: int
    novelty: float
    ev_per_token_hour: float

    def action(self) -> AllocationAction:
        if self.stance == AllocationStance.PARK or self.funding_multiplier <= 0.65:
            return AllocationAction.PARKED
        if self.calibration_label == CalibrationLabel.OVERCONFIDENT:
            return AllocationAction.ADVERSARIAL_AUDIT
        if self.calibration_label == CalibrationLabel.WELL_CALIBRATED and self.stance == AllocationStance.PURSE:
            return AllocationAction.LEASE_FIRST
        return AllocationAction.STANDARD_LEASE


@dataclass(frozen=True)
class AllocationDecision:
    program_id: str
    action: AllocationAction
    priority: int
    rationale: str
    signal_hash: str


@dataclass(frozen=True)
class BrierAllocationActuatorResult:
    decisions: tuple[AllocationDecision, ...]
    composite_multiplier: float
    actuator_hash: str
    lease_first_count: int = 0
    adversarial_count: int = 0
    parked_count: int = 0

    def __post_init__(self):
        object.__dict__  # silence linters on frozen post-init


class BrierAllocationActuator:
    """Converts Brier signals into sealed agenda-priority decisions."""

    WELL_CALIBRATED_BOOST = 50
    UNDERCONFIDENT_BOOST = 25
    OVERCONFIDENT_PENALTY = -40
    PARK_FLOOR = -100
    ADVERSARIAL_FLAG_BOOST = 75

    def __init__(self, base_priority: int = 0):
        self._base_priority = base_priority
        self._counter = 0

    def allocate(self, signals: list[BrierAllocationSignal]) -> BrierAllocationActuatorResult:
        decisions: list[AllocationDecision] = []
        lease_first = adversarial = parked = 0
        for signal in signals:
            self._counter += 1
            action = signal.action()
            priority = self._base_priority + self._priority_for(signal, action)
            rationale = self._rationale(signal, action)
            sig_hash = self._signal_hash(signal)
            decisions.append(
                AllocationDecision(
                    program_id=signal.program_id,
                    action=action,
                    priority=priority,
                    rationale=rationale,
                    signal_hash=sig_hash,
                )
            )
            if action == AllocationAction.LEASE_FIRST:
                lease_first += 1
            elif action == AllocationAction.ADVERSARIAL_AUDIT:
                adversarial += 1
            elif action == AllocationAction.PARKED:
                parked += 1
        composite = round(sum(s.funding_multiplier for s in signals) / max(1, len(signals)), 4)
        actuator_hash = self._actuator_hash(decisions)
        return BrierAllocationActuatorResult(
            decisions=tuple(decisions),
            composite_multiplier=composite,
            actuator_hash=actuator_hash,
            lease_first_count=lease_first,
            adversarial_count=adversarial,
            parked_count=parked,
        )

    def _priority_for(self, signal: BrierAllocationSignal, action: AllocationAction) -> int:
        if action == AllocationAction.PARKED:
            return self.PARK_FLOOR
        if action == AllocationAction.ADVERSARIAL_AUDIT:
            return self.ADVERSARIAL_FLAG_BOOST
        boost = 0
        if signal.calibration_label == CalibrationLabel.WELL_CALIBRATED:
            boost = self.WELL_CALIBRATED_BOOST
        elif signal.calibration_label == CalibrationLabel.UNDERCONFIDENT:
            boost = self.UNDERCONFIDENT_BOOST
        elif signal.calibration_label == CalibrationLabel.OVERCONFIDENT:
            boost = self.OVERCONFIDENT_PENALTY
        # novelty and evidence nudge
        boost += int(signal.novelty * 10)
        boost += min(signal.evidence_count, 5)
        if action == AllocationAction.LEASE_FIRST:
            boost += 20
        return boost

    def _rationale(self, signal: BrierAllocationSignal, action: AllocationAction) -> str:
        parts = [f"label={signal.calibration_label.value}", f"mult={signal.funding_multiplier:.2f}", f"stance={signal.stance.value}"]
        if action == AllocationAction.ADVERSARIAL_AUDIT:
            parts.append("forced refutation attempt")
        if action == AllocationAction.LEASE_FIRST:
            parts.append("top-tier calibration + pursue stance")
        if action == AllocationAction.PARKED:
            parts.append("below funding floor")
        return "; ".join(parts)

    def _signal_hash(self, signal: BrierAllocationSignal) -> str:
        payload = json.dumps(
            {
                "id": signal.program_id,
                "m": signal.funding_multiplier,
                "l": signal.calibration_label.value,
                "s": signal.stance.value,
                "b": signal.brier_mean,
                "e": signal.evidence_count,
                "n": signal.novelty,
                "ev": signal.ev_per_token_hour,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def _actuator_hash(self, decisions: list[AllocationDecision]) -> str:
        payload = json.dumps(
            [{"id": d.program_id, "a": d.action.value, "p": d.priority, "h": d.signal_hash} for d in decisions],
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest()


class BrierAllocationActuatorVerifier:
    """Verifies actuator seals recompute identically."""

    def verify(self, result: BrierAllocationActuatorResult) -> bool:
        payload = json.dumps(
            [{"id": d.program_id, "a": d.action.value, "p": d.priority, "h": d.signal_hash} for d in result.decisions],
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest() == result.actuator_hash


class BrierAllocationActuatorMarkdown:
    """Zero-JavaScript renderer for the audit page."""

    def render(self, result: BrierAllocationActuatorResult) -> str:
        lines = [
            "# Brier Allocation Actuator",
            "",
            f"Composite multiplier: {result.composite_multiplier}",
            f"Lease-first: {result.lease_first_count}",
            f"Adversarial audits: {result.adversarial_count}",
            f"Parked: {result.parked_count}",
            "",
            "| Program | Action | Priority | Rationale |",
            "|---|---|---|---|",
        ]
        for d in result.decisions:
            lines.append(f"| {d.program_id} | {d.action.value} | {d.priority} | {d.rationale} |")
        lines.append("")
        lines.append(f"Seal: `{result.actuator_hash[:16]}`")
        return "\n".join(lines)
