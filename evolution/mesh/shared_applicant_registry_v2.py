"""Shared applicant registry extended with brief-pressure as a fourth trust axis.

Axes: replay fidelity, cornered ratio, rejection ratio, brief-pressure ratio.
The pressure axis is derived from the brief-pressure signal and compounds
with the existing three-axis profile to produce a four-dimensional trust
reading per applicant per federation.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


AXIS_NAMES = ("replay_fidelity", "cornered_ratio", "rejection_ratio", "brief_pressure")


class RegistryError(Exception):
    """Base error for the extended registry."""


class DuplicateFederationEntry(RegistryError):
    """Same applicant-federation pair submitted twice."""


class InvalidAxisBounds(RegistryError):
    """An axis value falls outside zero-to-one."""


class EmptyApplicantId(RegistryError):
    """Applicant ID must be non-empty."""


class EmptyFederationId(RegistryError):
    """Federation ID must be non-empty."""


@dataclass(frozen=True)
class FourAxisTrustEntry:
    """One federation's four-axis reading of one applicant."""

    applicant_id: str
    federation_id: str
    replay_fidelity: float
    cornered_ratio: float
    rejection_ratio: float
    brief_pressure: float

    def __post_init__(self) -> None:
        if not self.applicant_id:
            raise EmptyApplicantId("applicant_id must be non-empty")
        if not self.federation_id:
            raise EmptyFederationId("federation_id must be non-empty")
        for name in AXIS_NAMES:
            value = getattr(self, name)
            if not (0.0 <= value <= 1.0):
                raise InvalidAxisBounds(f"{name}={value} out of bounds [0, 1]")

    @property
    def entry_hash(self) -> str:
        payload = {
            "applicant_id": self.applicant_id,
            "federation_id": self.federation_id,
            "replay_fidelity": self.replay_fidelity,
            "cornered_ratio": self.cornered_ratio,
            "rejection_ratio": self.rejection_ratio,
            "brief_pressure": self.brief_pressure,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

    def to_dict(self) -> Dict:
        return {
            "applicant_id": self.applicant_id,
            "federation_id": self.federation_id,
            "replay_fidelity": self.replay_fidelity,
            "cornered_ratio": self.cornered_ratio,
            "rejection_ratio": self.rejection_ratio,
            "brief_pressure": self.brief_pressure,
            "entry_hash": self.entry_hash,
        }


@dataclass(frozen=True)
class FourAxisApplicantProfile:
    """Aggregated four-axis profile across federations for one applicant."""

    applicant_id: str
    entries: Tuple[FourAxisTrustEntry, ...]

    @property
    def federation_count(self) -> int:
        return len(self.entries)

    def _axis_stats(self, name: str) -> Dict[str, float]:
        values = [getattr(e, name) for e in self.entries]
        return {
            "min": min(values) if values else 0.0,
            "max": max(values) if values else 0.0,
            "mean": sum(values) / len(values) if values else 0.0,
        }

    @property
    def replay_fidelity_stats(self) -> Dict[str, float]:
        return self._axis_stats("replay_fidelity")

    @property
    def cornered_ratio_stats(self) -> Dict[str, float]:
        return self._axis_stats("cornered_ratio")

    @property
    def rejection_ratio_stats(self) -> Dict[str, float]:
        return self._axis_stats("rejection_ratio")

    @property
    def brief_pressure_stats(self) -> Dict[str, float]:
        return self._axis_stats("brief_pressure")

    @property
    def composite_trust(self) -> float:
        """Mean across federations of per-entry composite trust.

        Per-entry composite = replay_fidelity * (1 - cornered_ratio)
        * (1 - rejection_ratio) * (1 - brief_pressure).
        """
        if not self.entries:
            return 0.0
        composites = [
            e.replay_fidelity
            * (1.0 - e.cornered_ratio)
            * (1.0 - e.rejection_ratio)
            * (1.0 - e.brief_pressure)
            for e in self.entries
        ]
        return sum(composites) / len(composites)

    @property
    def elevated_pressure(self) -> bool:
        """True when mean brief-pressure across federations exceeds 0.5."""
        return self.brief_pressure_stats["mean"] > 0.5

    @property
    def profile_hash(self) -> str:
        payload = {
            "applicant_id": self.applicant_id,
            "entries": sorted(e.entry_hash for e in self.entries),
            "composite_trust": self.composite_trust,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

    def to_dict(self) -> Dict:
        return {
            "applicant_id": self.applicant_id,
            "federation_count": self.federation_count,
            "replay_fidelity": self.replay_fidelity_stats,
            "cornered_ratio": self.cornered_ratio_stats,
            "rejection_ratio": self.rejection_ratio_stats,
            "brief_pressure": self.brief_pressure_stats,
            "composite_trust": self.composite_trust,
            "elevated_pressure": self.elevated_pressure,
            "profile_hash": self.profile_hash,
        }


@dataclass
class SharedApplicantRegistryV2:
    """Registry holding four-axis trust entries, keyed by applicant-federation."""

    _entries: Dict[Tuple[str, str], FourAxisTrustEntry] = field(default_factory=dict)

    def add(self, entry: FourAxisTrustEntry) -> None:
        key = (entry.applicant_id, entry.federation_id)
        if key in self._entries:
            raise DuplicateFederationEntry(
                f"entry for applicant={entry.applicant_id} "
                f"federation={entry.federation_id} already exists"
            )
        self._entries[key] = entry

    def get_profile(self, applicant_id: str) -> FourAxisApplicantProfile:
        entries = tuple(
            e for (aid, _), e in self._entries.items() if aid == applicant_id
        )
        return FourAxisApplicantProfile(applicant_id=applicant_id, entries=entries)

    @property
    def applicant_count(self) -> int:
        return len({aid for (aid, _) in self._entries})

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    @property
    def registry_hash(self) -> str:
        payload = sorted(e.entry_hash for e in self._entries.values())
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()

    def to_dict(self) -> Dict:
        return {
            "applicant_count": self.applicant_count,
            "entry_count": self.entry_count,
            "registry_hash": self.registry_hash,
            "profiles": sorted(
                (self.get_profile(aid).to_dict() for aid in {a for (a, _) in self._entries}),
                key=lambda p: p["applicant_id"],
            ),
        }


class RegistryVerifier:
    """Recomputes registry and profile hashes independently."""

    @staticmethod
    def verify_entry(entry: FourAxisTrustEntry, expected_hash: str) -> bool:
        return entry.entry_hash == expected_hash

    @staticmethod
    def verify_profile(profile: FourAxisApplicantProfile, expected_hash: str) -> bool:
        return profile.profile_hash == expected_hash

    @staticmethod
    def verify_registry(registry: SharedApplicantRegistryV2, expected_hash: str) -> bool:
        return registry.registry_hash == expected_hash
