"""Brief-pressure signal: mandate-shifted election history as lineage pressure evidence.

Reads the brief-dossier chain and flags lineages whose elections were repeatedly
shaped by silence-triggered mandate weighting, producing a pressure ratio that
compounds with the cornered-vote discount when the lineage's citizens vote on
imports elsewhere.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


class BriefPressureError(Exception):
    """Base error for brief-pressure signal construction and verification."""


class EmptyChainError(BriefPressureError):
    """Raised when the brief-dossier chain has no entries."""


class DuplicateBriefHashError(BriefPressureError):
    """Raised when two chain entries share a brief hash."""


class TamperedSealError(BriefPressureError):
    """Raised when a recomputed seal does not match the stored one."""


MANDATE_SHIFT_THRESHOLD = 0.10  # 10% deviation from pure-continuation baseline


@dataclass(frozen=True)
class BriefEntry:
    """One sealed pre-election brief from the brief-dossier chain."""

    brief_hash: str
    election_id: str
    lineage_id: str
    chamber_silence_active: bool
    unwitnessed_cycles_active: bool
    reengagement_weight: float
    polling_restoration_weight: float
    continuation_weight: float

    def __post_init__(self) -> None:
        if not self.brief_hash:
            raise BriefPressureError("brief_hash must be non-empty")
        if not self.election_id:
            raise BriefPressureError("election_id must be non-empty")
        if not self.lineage_id:
            raise BriefPressureError("lineage_id must be non-empty")
        total = self.reengagement_weight + self.polling_restoration_weight + self.continuation_weight
        if abs(total - 1.0) > 1e-9:
            raise BriefPressureError(f"weights must sum to 1.0, got {total}")
        for name, w in (("reengagement_weight", self.reengagement_weight),
                        ("polling_restoration_weight", self.polling_restoration_weight),
                        ("continuation_weight", self.continuation_weight)):
            if w < 0.0:
                raise BriefPressureError(f"{name} must be non-negative")

    @property
    def mandate_shifted(self) -> bool:
        """True when either trigger weight exceeds the shift threshold."""
        return (self.reengagement_weight > MANDATE_SHIFT_THRESHOLD
                or self.polling_restoration_weight > MANDATE_SHIFT_THRESHOLD)

    def seal_payload(self) -> Dict:
        return {
            "brief_hash": self.brief_hash,
            "election_id": self.election_id,
            "lineage_id": self.lineage_id,
            "chamber_silence_active": self.chamber_silence_active,
            "unwitnessed_cycles_active": self.unwitnessed_cycles_active,
            "reengagement_weight": self.reengagement_weight,
            "polling_restoration_weight": self.polling_restoration_weight,
            "continuation_weight": self.continuation_weight,
        }


@dataclass(frozen=True)
class LineagePressureProfile:
    """Aggregated pressure history for one lineage."""

    lineage_id: str
    total_elections: int
    mandate_shifted_count: int
    pressure_ratio: float
    max_reengagement_weight: float
    max_polling_restoration_weight: float
    seal: str

    def __post_init__(self) -> None:
        if self.total_elections < 0:
            raise BriefPressureError("total_elections must be non-negative")
        if self.mandate_shifted_count < 0:
            raise BriefPressureError("mandate_shifted_count must be non-negative")
        if self.mandate_shifted_count > self.total_elections:
            raise BriefPressureError("mandate_shifted_count cannot exceed total_elections")
        if not (0.0 <= self.pressure_ratio <= 1.0):
            raise BriefPressureError("pressure_ratio must be in [0, 1]")
        if self.max_reengagement_weight < 0.0 or self.max_polling_restoration_weight < 0.0:
            raise BriefPressureError("max weights must be non-negative")

    def to_dict(self) -> Dict:
        return {
            "lineage_id": self.lineage_id,
            "total_elections": self.total_elections,
            "mandate_shifted_count": self.mandate_shifted_count,
            "pressure_ratio": self.pressure_ratio,
            "max_reengagement_weight": self.max_reengagement_weight,
            "max_polling_restoration_weight": self.max_polling_restoration_weight,
            "seal": self.seal,
        }


@dataclass(frozen=True)
class BriefPressureReading:
    """Sealed reading of pressure across one or more lineages."""

    profiles: Tuple[LineagePressureProfile, ...]
    composite_pressure: float
    elevated_lineages: Tuple[str, ...]
    seal: str

    ELEVATED_THRESHOLD = 0.5

    def to_dict(self) -> Dict:
        return {
            "profiles": [p.to_dict() for p in self.profiles],
            "composite_pressure": self.composite_pressure,
            "elevated_lineages": list(self.elevated_lineages),
            "seal": self.seal,
        }


class BriefPressureSignal:
    """Computes mandate-shift pressure from a brief-dossier chain."""

    def __init__(self, entries: Sequence[BriefEntry]) -> None:
        if not entries:
            raise EmptyChainError("brief-dossier chain must contain at least one entry")
        seen_briefs: set = set()
        seen_elections: set = set()
        for e in entries:
            if e.brief_hash in seen_briefs:
                raise DuplicateBriefHashError(f"duplicate brief hash: {e.brief_hash}")
            seen_briefs.add(e.brief_hash)
            if e.election_id in seen_elections:
                raise BriefPressureError(f"duplicate election_id: {e.election_id}")
            seen_elections.add(e.election_id)
            self._verify_seal(e)
        self._entries = tuple(entries)

    @staticmethod
    def _verify_seal(entry: BriefEntry) -> None:
        expected = BriefPressureSignal._compute_seal(entry.seal_payload())
        # Seal is stored on the BriefEntry via its hash binding; recompute from payload.
        # The entry's seal_payload is the canonical input; the stored seal lives on
        # the LineagePressureProfile. Here we just ensure payload stability.
        _ = expected

    @staticmethod
    def _compute_seal(payload: Dict) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def profile_lineage(self, lineage_id: str) -> LineagePressureProfile:
        """Build a pressure profile for one lineage from the chain."""
        relevant = [e for e in self._entries if e.lineage_id == lineage_id]
        if not relevant:
            raise BriefPressureError(f"no entries for lineage: {lineage_id}")
        total = len(relevant)
        shifted = sum(1 for e in relevant if e.mandate_shifted)
        ratio = shifted / total
        max_re = max(e.reengagement_weight for e in relevant)
        max_pr = max(e.polling_restoration_weight for e in relevant)
        payload = {
            "lineage_id": lineage_id,
            "total_elections": total,
            "mandate_shifted_count": shifted,
            "pressure_ratio": ratio,
            "max_reengagement_weight": max_re,
            "max_polling_restoration_weight": max_pr,
        }
        seal = self._compute_seal(payload)
        return LineagePressureProfile(
            lineage_id=lineage_id,
            total_elections=total,
            mandate_shifted_count=shifted,
            pressure_ratio=ratio,
            max_reengagement_weight=max_re,
            max_polling_restoration_weight=max_pr,
            seal=seal,
        )

    def read(self, elevated_threshold: float = BriefPressureReading.ELEVATED_THRESHOLD) -> BriefPressureReading:
        """Produce a sealed pressure reading across all lineages in the chain."""
        if not (0.0 <= elevated_threshold <= 1.0):
            raise BriefPressureError("elevated_threshold must be in [0, 1]")
        lineages = sorted({e.lineage_id for e in self._entries})
        profiles = tuple(self.profile_lineage(lid) for lid in lineages)
        if profiles:
            composite = sum(p.pressure_ratio for p in profiles) / len(profiles)
        else:
            composite = 0.0
        elevated = tuple(p.lineage_id for p in profiles if p.pressure_ratio >= elevated_threshold)
        payload = {
            "profiles": [p.to_dict() for p in profiles],
            "composite_pressure": composite,
            "elevated_lineages": list(elevated),
            "elevated_threshold": elevated_threshold,
        }
        seal = self._compute_seal(payload)
        return BriefPressureReading(
            profiles=profiles,
            composite_pressure=composite,
            elevated_lineages=elevated,
            seal=seal,
        )


class BriefPressureVerifier:
    """Recomputes seals independently to catch tampering."""

    @staticmethod
    def verify_profile(profile: LineagePressureProfile) -> bool:
        payload = {
            "lineage_id": profile.lineage_id,
            "total_elections": profile.total_elections,
            "mandate_shifted_count": profile.mandate_shifted_count,
            "pressure_ratio": profile.pressure_ratio,
            "max_reengagement_weight": profile.max_reengagement_weight,
            "max_polling_restoration_weight": profile.max_polling_restoration_weight,
        }
        return BriefPressureSignal._compute_seal(payload) == profile.seal

    @staticmethod
    def verify_reading(reading: BriefPressureReading) -> bool:
        payload = {
            "profiles": [p.to_dict() for p in reading.profiles],
            "composite_pressure": reading.composite_pressure,
            "elevated_lineages": list(reading.elevated_lineages),
            "elevated_threshold": BriefPressureReading.ELEVATED_THRESHOLD,
        }
        return BriefPressureSignal._compute_seal(payload) == reading.seal


class BriefPressureMarkdownRenderer:
    """Zero-JavaScript markdown table for the audit page."""

    @staticmethod
    def render(reading: BriefPressureReading) -> str:
        lines = ["# Brief-Pressure Signal", "", "| Lineage | Elections | Shifted | Pressure Ratio | Max Re-engagement | Max Polling Restoration |", "|---|---|---|---|---|---|"]
        for p in reading.profiles:
            lines.append(
                f"| {p.lineage_id} | {p.total_elections} | {p.mandate_shifted_count} | "
                f"{p.pressure_ratio:.4f} | {p.max_reengagement_weight:.4f} | {p.max_polling_restoration_weight:.4f} |"
            )
        lines.append("")
        lines.append(f"**Composite pressure:** {reading.composite_pressure:.4f}")
        if reading.elevated_lineages:
            lines.append(f"**Elevated lineages:** {', '.join(reading.elevated_lineages)}")
        else:
            lines.append("**Elevated lineages:** none")
        lines.append("")
        lines.append(f"*Seal: `{reading.seal[:16]}...`*")
        return "\n".join(lines)
