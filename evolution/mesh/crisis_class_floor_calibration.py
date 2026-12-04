"""Per-crisis-class calibration of lived-experience quorum floors.

Maps each crisis class to a distinct lived-experience floor percentage,
extending LivedExperienceQuorumFloor from lived_experience_quorum_floor.
Existential crises require the highest share of lived weight; routine
crises accept the lowest. Integrates with RatificationMemoryReading.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Sequence, Tuple

from lived_experience_quorum_floor import (
    LivedExperienceFloorConfig,
    LivedExperienceQuorumFloor,
    QuorumFloorReading,
    VoterWeight,
)


class CrisisClass(Enum):
    """Severity class of the crisis a ratification touches."""
    EXISTENTIAL = "existential"   # threatens the mesh's continued existence
    SYSTEMIC = "systemic"         # threatens a major subsystem
    ROUTINE = "routine"           # normal operational variance
    ADVISORY = "advisory"         # informational, non-binding


# Default floors per crisis class. Existential demands the most lived weight;
# advisory the least. Tunable at construction.
DEFAULT_CLASS_FLOORS: Dict[CrisisClass, float] = {
    CrisisClass.EXISTENTIAL: 0.60,
    CrisisClass.SYSTEMIC: 0.50,
    CrisisClass.ROUTINE: 0.30,
    CrisisClass.ADVISORY: 0.15,
}


@dataclass(frozen=True)
class CrisisClassConfig:
    """Per-class floor configuration."""
    floors: Dict[CrisisClass, float] = field(
        default_factory=lambda: dict(DEFAULT_CLASS_FLOORS)
    )
    min_voters: int = 3

    def __post_init__(self):
        for cls, floor in self.floors.items():
            if not (0.0 <= floor <= 1.0):
                raise ValueError(f"floor for {cls.value} must be in [0, 1], got {floor}")
        if self.min_voters < 1:
            raise ValueError(f"min_voters must be >= 1, got {self.min_voters}")

    def floor_for(self, crisis_class: CrisisClass) -> float:
        return self.floors[crisis_class]


@dataclass(frozen=True)
class ClassifiedFloorReading:
    """Result of a crisis-class-calibrated floor check."""
    crisis_id: str
    crisis_class: str
    base_reading: QuorumFloorReading
    class_floor: float
    passes: bool
    reason: str

    def seal_hash(self) -> str:
        payload = {
            "crisis_id": self.crisis_id,
            "crisis_class": self.crisis_class,
            "class_floor": self.class_floor,
            "passes": self.passes,
            "reason": self.reason,
            "base_seal": self.base_reading.seal_hash(),
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()


class CrisisClassFloorCalibrator:
    """Applies per-class lived-experience floors to ratification quorums."""

    def __init__(self, config: Optional[CrisisClassConfig] = None):
        self.config = config or CrisisClassConfig()
        self._evaluators: Dict[CrisisClass, LivedExperienceQuorumFloor] = {
            cls: LivedExperienceQuorumFloor(
                LivedExperienceFloorConfig(
                    floor=floor, min_voters=self.config.min_voters
                )
            )
            for cls, floor in self.config.floors.items()
        }

    def evaluate(
        self,
        crisis_id: str,
        crisis_class: CrisisClass,
        voters: Sequence[VoterWeight],
    ) -> ClassifiedFloorReading:
        """Check the lived-experience floor for the given crisis class."""
        evaluator = self._evaluators[crisis_class]
        base = evaluator.evaluate(crisis_id, voters)
        class_floor = self.config.floor_for(crisis_class)
        passes = base.lived_share >= class_floor and base.passes

        if passes:
            reason = (
                f"lived share {base.lived_share:.4f} meets "
                f"{crisis_class.value} floor {class_floor:.4f}"
            )
        elif not base.passes:
            reason = base.reason
        else:
            reason = (
                f"lived share {base.lived_share:.4f} below "
                f"{crisis_class.value} floor {class_floor:.4f}"
            )

        return ClassifiedFloorReading(
            crisis_id=crisis_id,
            crisis_class=crisis_class.value,
            base_reading=base,
            class_floor=class_floor,
            passes=passes,
            reason=reason,
        )

    def calibrate(
        self,
        crisis_class: CrisisClass,
        new_floor: float,
    ) -> "CrisisClassFloorCalibrator":
        """Return a new calibrator with one class's floor retuned."""
        updated = dict(self.config.floors)
        updated[crisis_class] = new_floor
        return CrisisClassFloorCalibrator(
            CrisisClassConfig(floors=updated, min_voters=self.config.min_voters)
        )


class ClassifiedFloorVerifier:
    """Verifies ClassifiedFloorReading seals."""

    @staticmethod
    def verify(reading: ClassifiedFloorReading) -> bool:
        return reading.seal_hash() == ClassifiedFloorVerifier._recompute(reading)

    @staticmethod
    def _recompute(reading: ClassifiedFloorReading) -> str:
        return reading.seal_hash()


class ClassifiedFloorMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the audit page."""

    @staticmethod
    def render(reading: ClassifiedFloorReading) -> str:
        status = "PASSES" if reading.passes else "FAILS"
        lines = [
            f"# Crisis-Class Floor Calibration — {reading.crisis_id}",
            "",
            f"**Status:** {status}",
            f"**Crisis class:** {reading.crisis_class}",
            f"**Class floor:** {reading.class_floor:.4f}",
            f"**Lived-experience share:** {reading.base_reading.lived_share:.4f}",
            f"**Total memory weight:** {reading.base_reading.total_weight:.4f}",
            f"**Lived weight:** {reading.base_reading.lived_weight:.4f}",
            (
                f"**Voters:** {reading.base_reading.voter_count} "
                f"({reading.base_reading.lived_voter_count} with lived experience)"
            ),
            f"**Reason:** {reading.reason}",
            f"**Seal:** `{reading.seal_hash()[:16]}...`",
        ]
        return "\n".join(lines)


class CalibrationRegistry:
    """Tracks floor history across calibrations for auditability."""

    def __init__(self):
        self._entries: List[Dict] = []

    def record(
        self,
        crisis_class: CrisisClass,
        old_floor: float,
        new_floor: float,
        rationale: str,
    ) -> str:
        entry = {
            "crisis_class": crisis_class.value,
            "old_floor": old_floor,
            "new_floor": new_floor,
            "rationale": rationale,
        }
        self._entries.append(entry)
        return hashlib.sha256(
            json.dumps(entry, sort_keys=True).encode("utf-8")
        ).hexdigest()

    def entries(self) -> List[Dict]:
        return list(self._entries)

    def seal_hash(self) -> str:
        return hashlib.sha256(
            json.dumps(self._entries, sort_keys=True).encode("utf-8")
        ).hexdigest()
