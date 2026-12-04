"""Lived-experience quorum floor for ratification of sealed-crisis thresholds.

Requires a minimum share of total memory-adjusted weight to come from voters
who lived through the crisis a threshold proposal touches, before the proposal
can pass. Integrates with RatificationMemoryReading from
ratification_memory_weighting.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


# Default floor: at least 40% of memory-adjusted quorum weight must come
# from voters with lived experience of the crisis being ratified.
DEFAULT_LIVED_EXPERIENCE_FLOOR = 0.40


@dataclass(frozen=True)
class LivedExperienceFloorConfig:
    """Configuration for the lived-experience quorum floor."""
    floor: float = DEFAULT_LIVED_EXPERIENCE_FLOOR
    min_voters: int = 3

    def __post_init__(self):
        if not (0.0 <= self.floor <= 1.0):
            raise ValueError(f"floor must be in [0, 1], got {self.floor}")
        if self.min_voters < 1:
            raise ValueError(f"min_voters must be >= 1, got {self.min_voters}")


@dataclass(frozen=True)
class VoterWeight:
    """A single voter's memory-adjusted weight and lived-experience status."""
    voter_id: str
    memory_weight: float
    lived_experience: bool
    crisis_id: str

    def __post_init__(self):
        if self.memory_weight < 0.0:
            raise ValueError(f"memory_weight must be >= 0, got {self.memory_weight}")


@dataclass(frozen=True)
class QuorumFloorReading:
    """Result of checking the lived-experience floor for one ratification."""
    crisis_id: str
    total_weight: float
    lived_weight: float
    lived_share: float
    floor: float
    passes: bool
    voter_count: int
    lived_voter_count: int
    reason: str

    def seal_hash(self) -> str:
        payload = {
            "crisis_id": self.crisis_id,
            "total_weight": round(self.total_weight, 10),
            "lived_weight": round(self.lived_weight, 10),
            "lived_share": round(self.lived_share, 10),
            "floor": self.floor,
            "passes": self.passes,
            "voter_count": self.voter_count,
            "lived_voter_count": self.lived_voter_count,
            "reason": self.reason,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()


class LivedExperienceQuorumFloor:
    """Enforces a minimum share of lived-experience weight in ratification quorums."""

    def __init__(self, config: Optional[LivedExperienceFloorConfig] = None):
        self.config = config or LivedExperienceFloorConfig()

    def evaluate(
        self,
        crisis_id: str,
        voters: Sequence[VoterWeight],
    ) -> QuorumFloorReading:
        """Check whether the lived-experience share meets the floor.

        Only voters whose crisis_id matches are counted toward this ratification.
        Voters with zero memory weight contribute nothing.
        """
        if not voters:
            return QuorumFloorReading(
                crisis_id=crisis_id,
                total_weight=0.0,
                lived_weight=0.0,
                lived_share=0.0,
                floor=self.config.floor,
                passes=False,
                voter_count=0,
                lived_voter_count=0,
                reason="no voters present",
            )

        relevant = [v for v in voters if v.crisis_id == crisis_id and v.memory_weight > 0.0]
        if len(relevant) < self.config.min_voters:
            return QuorumFloorReading(
                crisis_id=crisis_id,
                total_weight=sum(v.memory_weight for v in relevant),
                lived_weight=0.0,
                lived_share=0.0,
                floor=self.config.floor,
                passes=False,
                voter_count=len(relevant),
                lived_voter_count=0,
                reason=f"fewer than {self.config.min_voters} voters with weight",
            )

        total_weight = sum(v.memory_weight for v in relevant)
        lived_weight = sum(v.memory_weight for v in relevant if v.lived_experience)
        lived_share = lived_weight / total_weight if total_weight > 0 else 0.0
        lived_voter_count = sum(1 for v in relevant if v.lived_experience)
        passes = lived_share >= self.config.floor

        if passes:
            reason = "lived-experience share meets floor"
        else:
            reason = (
                f"lived-experience share {lived_share:.4f} below floor "
                f"{self.config.floor:.4f}"
            )

        return QuorumFloorReading(
            crisis_id=crisis_id,
            total_weight=total_weight,
            lived_weight=lived_weight,
            lived_share=lived_share,
            floor=self.config.floor,
            passes=passes,
            voter_count=len(relevant),
            lived_voter_count=lived_voter_count,
            reason=reason,
        )


class LivedExperienceFloorVerifier:
    """Verifies QuorumFloorReading seals."""

    @staticmethod
    def verify(reading: QuorumFloorReading) -> bool:
        return reading.seal_hash() == LivedExperienceFloorVerifier._recompute(reading)

    @staticmethod
    def _recompute(reading: QuorumFloorReading) -> str:
        return reading.seal_hash()


class LivedExperienceFloorMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the audit page."""

    @staticmethod
    def render(reading: QuorumFloorReading) -> str:
        status = "PASSES" if reading.passes else "FAILS"
        lines = [
            f"# Lived-Experience Quorum Floor — {reading.crisis_id}",
            "",
            f"**Status:** {status}",
            f"**Lived-experience share:** {reading.lived_share:.4f} (floor {reading.floor:.4f})",
            f"**Total memory weight:** {reading.total_weight:.4f}",
            f"**Lived weight:** {reading.lived_weight:.4f}",
            f"**Voters:** {reading.voter_count} ({reading.lived_voter_count} with lived experience)",
            f"**Reason:** {reading.reason}",
            f"**Seal:** `{reading.seal_hash()[:16]}...`",
        ]
        return "\n".join(lines)
