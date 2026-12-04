"""Bridge crisis-class calibration seals into the divergence projection.

Reads CalibrationRegistry seals and feeds near-miss signals on existential
and systemic floors into the DivergenceProjection as a new input axis.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CrisisClass(str, Enum):
    EXISTENTIAL = "existential"
    SYSTEMIC = "systemic"
    ROUTINE = "routine"
    ADVISORY = "advisory"


class FloorProximity(str, Enum):
    SAFE = "safe"
    NEAR_MISS = "near_miss"
    BREACH = "breach"


@dataclass(frozen=True)
class CalibrationSeal:
    crisis_class: CrisisClass
    floor_value: float
    current_lived_weight: float
    voter_count: int
    seal_hash: str

    def proximity(self) -> FloorProximity:
        if self.current_lived_weight >= self.floor_value:
            return FloorProximity.SAFE
        gap = self.floor_value - self.current_lived_weight
        if gap <= 0.10:
            return FloorProximity.NEAR_MISS
        return FloorProximity.BREACH


@dataclass(frozen=True)
class BridgeSignal:
    crisis_class: CrisisClass
    proximity: FloorProximity
    floor_value: float
    current_weight: float
    weight: float
    seal_hash: str


@dataclass(frozen=True)
class CalibrationDivergenceBridge:
    signals: tuple[BridgeSignal, ...]
    composite_weight: float
    bridge_hash: str

    @property
    def near_miss_count(self) -> int:
        return sum(1 for s in self.signals if s.proximity == FloorProximity.NEAR_MISS)

    @property
    def breach_count(self) -> int:
        return sum(1 for s in self.signals if s.proximity == FloorProximity.BREACH)


class CalibrationDivergenceBridgeBuilder:
    """Builds bridge signals from calibration seals."""

    CLASS_WEIGHTS = {
        CrisisClass.EXISTENTIAL: 1.0,
        CrisisClass.SYSTEMIC: 0.75,
        CrisisClass.ROUTINE: 0.4,
        CrisisClass.ADVISORY: 0.15,
    }

    def build(self, seals: list[CalibrationSeal]) -> CalibrationDivergenceBridge:
        signals: list[BridgeSignal] = []
        for seal in seals:
            proximity = seal.proximity()
            if proximity == FloorProximity.SAFE:
                continue
            weight = self.CLASS_WEIGHTS[seal.crisis_class]
            if proximity == FloorProximity.BREACH:
                weight *= 1.5
            signals.append(
                BridgeSignal(
                    crisis_class=seal.crisis_class,
                    proximity=proximity,
                    floor_value=seal.floor_value,
                    current_weight=seal.current_lived_weight,
                    weight=round(weight, 4),
                    seal_hash=seal.seal_hash,
                )
            )
        composite = round(sum(s.weight for s in signals), 4)
        payload = json.dumps(
            [{"c": s.crisis_class.value, "p": s.proximity.value, "w": s.weight, "h": s.seal_hash} for s in signals],
            sort_keys=True,
        )
        bridge_hash = hashlib.sha256(payload.encode()).hexdigest()
        return CalibrationDivergenceBridge(
            signals=tuple(signals),
            composite_weight=composite,
            bridge_hash=bridge_hash,
        )


class CalibrationDivergenceBridgeVerifier:
    """Verifies bridge seals recompute identically."""

    def verify(self, bridge: CalibrationDivergenceBridge) -> bool:
        payload = json.dumps(
            [{"c": s.crisis_class.value, "p": s.proximity.value, "w": s.weight, "h": s.seal_hash} for s in bridge.signals],
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest() == bridge.bridge_hash


class CalibrationDivergenceBridgeMarkdown:
    """Zero-JavaScript renderer for the audit page."""

    def render(self, bridge: CalibrationDivergenceBridge) -> str:
        lines = ["# Calibration-Divergence Bridge", "", f"Composite weight: {bridge.composite_weight}", f"Near-misses: {bridge.near_miss_count}", f"Breaches: {bridge.breach_count}", "", "| Class | Proximity | Floor | Current | Weight |", "|---|---|---|---|---|"]
        for s in bridge.signals:
            lines.append(f"| {s.crisis_class.value} | {s.proximity.value} | {s.floor_value:.2f} | {s.current_weight:.2f} | {s.weight:.4f} |")
        lines.append("")
        lines.append(f"Seal: `{bridge.bridge_hash[:16]}`")
        return "\n".join(lines)
