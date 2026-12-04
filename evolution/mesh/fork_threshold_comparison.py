"""ForkThresholdComparison — diff threshold-change timelines across genome generations.

A mesh forking from an ancestor can compare the validated emergency-threshold band
it inherited against the band it evolved, seeing exactly where its constitutional
instincts diverged from its parent's.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class ThresholdBand:
    """A validated band of emergency-threshold sensitivity."""
    generation: str
    low: float
    high: float
    entries: int
    source_hash: str

    def contains(self, value: float) -> bool:
        return self.low <= value <= self.high

    def width(self) -> float:
        return self.high - self.low


@dataclass(frozen=True)
class BandDivergence:
    """Where two bands disagree."""
    ancestor_generation: str
    descendant_generation: str
    ancestor_only: List[float]   # sensitivity values valid in ancestor, not descendant
    descendant_only: List[float]  # valid in descendant, not ancestor
    overlap_low: float
    overlap_high: float
    divergence_score: float       # 0 = identical bands, 1 = no overlap

    def seal_payload(self) -> Dict:
        return {
            "ancestor": self.ancestor_generation,
            "descendant": self.descendant_generation,
            "ancestor_only": sorted(self.ancestor_only),
            "descendant_only": sorted(self.descendant_only),
            "overlap": [self.overlap_low, self.overlap_high],
            "divergence_score": round(self.divergence_score, 6),
        }


class ForkThresholdComparison:
    """Compare threshold bands across two genome generations."""

    def __init__(self, ancestor: ThresholdBand, descendant: ThresholdBand):
        if ancestor.generation == descendant.generation:
            raise ValueError("ancestor and descendant must be different generations")
        self.ancestor = ancestor
        self.descendant = descendant

    def compare(self) -> BandDivergence:
        # Sample the union of both bands at fine granularity
        lo = min(self.ancestor.low, self.descendant.low)
        hi = max(self.ancestor.high, self.descendant.high)
        steps = 1000
        width = hi - lo if hi > lo else 1.0
        ancestor_only: List[float] = []
        descendant_only: List[float] = []
        overlap_lo: Optional[float] = None
        overlap_hi: Optional[float] = None
        for i in range(steps + 1):
            v = lo + (width * i / steps)
            in_a = self.ancestor.contains(v)
            in_d = self.descendant.contains(v)
            if in_a and not in_d:
                ancestor_only.append(round(v, 4))
            elif in_d and not in_a:
                descendant_only.append(round(v, 4))
            elif in_a and in_d:
                if overlap_lo is None:
                    overlap_lo = v
                overlap_hi = v
        if overlap_lo is None:
            overlap_lo = overlap_hi = 0.0
        # Divergence: fraction of the union range where bands disagree
        union_lo = lo
        union_hi = hi
        union_width = union_hi - union_lo if union_hi > union_lo else 1.0
        disagree = len(ancestor_only) + len(descendant_only)
        total = steps + 1
        divergence = disagree / total
        return BandDivergence(
            ancestor_generation=self.ancestor.generation,
            descendant_generation=self.descendant.generation,
            ancestor_only=ancestor_only[:: max(1, len(ancestor_only) // 5)],
            descendant_only=descendant_only[:: max(1, len(descendant_only) // 5)],
            overlap_low=round(overlap_lo, 4),
            overlap_high=round(overlap_hi, 4) if overlap_hi is not None else 0.0,
            divergence_score=round(divergence, 6),
        )

    def seal(self) -> str:
        payload = json.dumps(self.compare().seal_payload(), sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()


class ForkComparisonVerifier:
    """Recomputes a fork-comparison seal independently."""

    @staticmethod
    def verify(ancestor: ThresholdBand, descendant: ThresholdBand, seal: str) -> bool:
        return ForkThresholdComparison(ancestor, descendant).seal() == seal
