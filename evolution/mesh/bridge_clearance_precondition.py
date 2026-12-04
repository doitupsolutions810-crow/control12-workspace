"""Bridge-clearance precondition for ratification on crisis-class floors.

A proposal touching an existential crisis class cannot enter the quorum floor
evaluation unless the calibration-divergence bridge shows no active breaches
for that class. Near-misses on existential floors produce a sealed warning
but do not block; breaches block outright.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum

from evolution.mesh.calibration_divergence_bridge import (
    CalibrationDivergenceBridge,
    CrisisClass,
    FloorProximity,
)


class ClearanceStatus(str, Enum):
    CLEAR = "clear"
    WARNING = "warning"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class BridgeClearanceReading:
    crisis_class: CrisisClass
    status: ClearanceStatus
    breach_count: int
    near_miss_count: int
    composite_weight: float
    reading_hash: str


class BridgeClearancePrecondition:
    """Evaluates whether a proposal may proceed to quorum-floor evaluation."""

    BLOCKING_PROXIMITIES = {FloorProximity.BREACH}
    WARNING_PROXIMITIES = {FloorProximity.NEAR_MISS}

    def evaluate(
        self,
        crisis_class: CrisisClass,
        bridge: CalibrationDivergenceBridge,
    ) -> BridgeClearanceReading:
        class_signals = [s for s in bridge.signals if s.crisis_class == crisis_class]
        breaches = [s for s in class_signals if s.proximity in self.BLOCKING_PROXIMITIES]
        near_misses = [s for s in class_signals if s.proximity in self.WARNING_PROXIMITIES]

        if breaches:
            status = ClearanceStatus.BLOCKED
        elif near_misses:
            status = ClearanceStatus.WARNING
        else:
            status = ClearanceStatus.CLEAR

        payload = json.dumps(
            {
                "c": crisis_class.value,
                "s": status.value,
                "b": len(breaches),
                "n": len(near_misses),
                "w": bridge.composite_weight,
                "h": bridge.bridge_hash,
            },
            sort_keys=True,
        )
        reading_hash = hashlib.sha256(payload.encode()).hexdigest()
        return BridgeClearanceReading(
            crisis_class=crisis_class,
            status=status,
            breach_count=len(breaches),
            near_miss_count=len(near_misses),
            composite_weight=bridge.composite_weight,
            reading_hash=reading_hash,
        )


class BridgeClearancePreconditionVerifier:
    """Verifies clearance readings recompute identically."""

    def verify(self, reading: BridgeClearanceReading, bridge: CalibrationDivergenceBridge) -> bool:
        payload = json.dumps(
            {
                "c": reading.crisis_class.value,
                "s": reading.status.value,
                "b": reading.breach_count,
                "n": reading.near_miss_count,
                "w": reading.composite_weight,
                "h": bridge.bridge_hash,
            },
            sort_keys=True,
        )
        return hashlib.sha256(payload.encode()).hexdigest() == reading.reading_hash


class BridgeClearanceMarkdown:
    """Zero-JavaScript renderer for the audit page."""

    def render(self, reading: BridgeClearanceReading) -> str:
        lines = [
            "# Bridge Clearance Precondition",
            "",
            f"Crisis class: {reading.crisis_class.value}",
            f"Status: {reading.status.value}",
            f"Breaches: {reading.breach_count}",
            f"Near-misses: {reading.near_miss_count}",
            f"Composite weight: {reading.composite_weight}",
            "",
            f"Seal: `{reading.reading_hash[:16]}`",
        ]
        return "\n".join(lines)
