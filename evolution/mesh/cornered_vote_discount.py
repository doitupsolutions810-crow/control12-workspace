"""Cornered-vote discount for imported lineage trust weighting.

Reads ratification precedents from the clause ancestry graph and classifies
each as willing or cornered based on whether the ratification fired under
an active bridge breach or erosion signal. A foreign mesh whose ratification
precedents show a pattern of cornered votes carries a trust discount,
because its constitutional memory is shaped by pressure instead of judgment.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class VoteClassification(Enum):
    WILLING = "willing"
    CORNERED = "cornered"


@dataclass(frozen=True)
class RatificationPrecedent:
    ratification_record_hash: str
    clause_id: str
    erosion_signal_hash: str
    active_breach: bool
    classification: VoteClassification

    def __post_init__(self):
        if not self.ratification_record_hash:
            raise ValueError("ratification_record_hash must be non-empty")
        if not self.clause_id:
            raise ValueError("clause_id must be non-empty")
        if not self.erosion_signal_hash:
            raise ValueError("erosion_signal_hash must be non-empty")


@dataclass(frozen=True)
class LineageVoteProfile:
    lineage_id: str
    precedents: tuple[RatificationPrecedent, ...]

    def __post_init__(self):
        if not self.lineage_id:
            raise ValueError("lineage_id must be non-empty")
        if len(self.precedents) < 1:
            raise ValueError("lineage must carry at least one ratification precedent")
        seen = set()
        for p in self.precedents:
            if p.ratification_record_hash in seen:
                raise ValueError(f"duplicate ratification record: {p.ratification_record_hash}")
            seen.add(p.ratification_record_hash)


@dataclass(frozen=True)
class CorneredVoteDiscount:
    lineage_id: str
    total_precedents: int
    cornered_count: int
    willing_count: int
    cornered_ratio: float
    discount: float
    reading_hash: str

    def __post_init__(self):
        if self.total_precedents < 1:
            raise ValueError("total_precedents must be positive")
        if self.cornered_count + self.willing_count != self.total_precedents:
            raise ValueError("cornered_count + willing_count must equal total_precedents")
        if not (0.0 <= self.cornered_ratio <= 1.0):
            raise ValueError("cornered_ratio must be in [0, 1]")
        if not (0.0 <= self.discount <= 1.0):
            raise ValueError("discount must be in [0, 1]")


class CorneredVoteDiscountComputer:
    """Computes the trust discount for a lineage based on its ratification posture."""

    CORNERED_WEIGHT = 0.6  # max discount when all precedents are cornered

    def compute(self, profile: LineageVoteProfile) -> CorneredVoteDiscount:
        cornered = sum(1 for p in profile.precedents if p.classification == VoteClassification.CORNERED)
        willing = profile.total_precedents - cornered if hasattr(profile, 'total_precedents') else len(profile.precedents) - cornered
        total = len(profile.precedents)
        ratio = cornered / total if total else 0.0
        discount = round(ratio * self.CORNERED_WEIGHT, 6)
        reading_hash = self._seal(profile.lineage_id, total, cornered, willing, ratio, discount)
        return CorneredVoteDiscount(
            lineage_id=profile.lineage_id,
            total_precedents=total,
            cornered_count=cornered,
            willing_count=willing,
            cornered_ratio=ratio,
            discount=discount,
            reading_hash=reading_hash,
        )

    @staticmethod
    def _seal(lineage_id: str, total: int, cornered: int, willing: int,
              ratio: float, discount: float) -> str:
        payload = {
            "lineage_id": lineage_id,
            "total_precedents": total,
            "cornered_count": cornered,
            "willing_count": willing,
            "cornered_ratio": ratio,
            "discount": discount,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class CorneredVoteDiscountVerifier:
    """Verifies a CorneredVoteDiscount against its source profile."""

    def __init__(self, computer: Optional[CorneredVoteDiscountComputer] = None):
        self._computer = computer or CorneredVoteDiscountComputer()

    def verify(self, profile: LineageVoteProfile, reading: CorneredVoteDiscount) -> bool:
        recomputed = self._computer.compute(profile)
        return recomputed.reading_hash == reading.reading_hash


class CorneredVoteDiscountMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the audit page."""

    def render(self, reading: CorneredVoteDiscount) -> str:
        lines = [
            f"# Cornered-Vote Discount: {reading.lineage_id}",
            "",
            f"- Total precedents: {reading.total_precedents}",
            f"- Cornered: {reading.cornered_count}",
            f"- Willing: {reading.willing_count}",
            f"- Cornered ratio: {reading.cornered_ratio:.4f}",
            f"- Trust discount: {reading.discount:.4f}",
            f"- Reading hash: `{reading.reading_hash[:16]}...`",
        ]
        return "\n".join(lines)
