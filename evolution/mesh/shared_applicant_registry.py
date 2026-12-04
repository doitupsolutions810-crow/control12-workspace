"""Shared applicant registry: a sealed, cross-federation index of compounded trust readings.

Any ratified mesh can query the registry before opening a bridge, so no alliance
has to independently discover what the collective already learned about an applicant.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple


# —— core record ——


@dataclass(frozen=True)
class FederationTrustEntry:
    """One federation's compounded trust reading for a single applicant."""

    federation_id: str
    applicant_id: str
    compounded_trust: float
    rejection_ratio: float
    cornered_ratio: float
    replay_fidelity: float
    sealed_at: str
    entry_hash: str

    def __post_init__(self) -> None:
        if not self.federation_id:
            raise ValueError("federation_id must be non-empty")
        if not self.applicant_id:
            raise ValueError("applicant_id must be non-empty")
        if not (0.0 <= self.compounded_trust <= 1.0):
            raise ValueError("compounded_trust must be in [0, 1]")
        if not (0.0 <= self.rejection_ratio <= 1.0):
            raise ValueError("rejection_ratio must be in [0, 1]")
        if not (0.0 <= self.cornered_ratio <= 1.0):
            raise ValueError("cornered_ratio must be in [0, 1]")
        if not (0.0 <= self.replay_fidelity <= 1.0):
            raise ValueError("replay_fidelity must be in [0, 1]")
        if not self.sealed_at:
            raise ValueError("sealed_at must be non-empty")
        expected = _entry_hash(
            self.federation_id,
            self.applicant_id,
            self.compounded_trust,
            self.rejection_ratio,
            self.cornered_ratio,
            self.replay_fidelity,
            self.sealed_at,
        )
        if self.entry_hash != expected:
            raise ValueError("entry_hash does not match payload")


# —— applicant profile ——


@dataclass(frozen=True)
class ApplicantProfile:
    """Aggregated view of one applicant across all federations."""

    applicant_id: str
    federation_count: int
    worst_compounded_trust: float
    best_compounded_trust: float
    mean_compounded_trust: float
    max_rejection_ratio: float
    max_cornered_ratio: float
    min_replay_fidelity: float
    registry_hash: str

    def __post_init__(self) -> None:
        if self.federation_count < 1:
            raise ValueError("federation_count must be >= 1")
        if not (0.0 <= self.worst_compounded_trust <= 1.0):
            raise ValueError("worst_compounded_trust out of bounds")
        if not (0.0 <= self.best_compounded_trust <= 1.0):
            raise ValueError("best_compounded_trust out of bounds")
        if self.worst_compounded_trust > self.best_compounded_trust:
            raise ValueError("worst trust cannot exceed best trust")


# —— registry ——


@dataclass(frozen=True)
class SharedApplicantRegistry:
    """Sealed cross-federation registry of compounded trust readings."""

    entries: Tuple[FederationTrustEntry, ...]
    profiles: Tuple[ApplicantProfile, ...]
    registry_hash: str
    entry_count: int

    def __post_init__(self) -> None:
        if len(self.entries) != self.entry_count:
            raise ValueError("entry_count mismatch")
        expected = _registry_hash(self.entries)
        if self.registry_hash != expected:
            raise ValueError("registry_hash does not match entries")
        # profiles must match entries
        by_applicant: Dict[str, List[FederationTrustEntry]] = defaultdict_list()
        for e in self.entries:
            by_applicant.setdefault(e.applicant_id, []).append(e)
        expected_profiles = tuple(
            _build_profile(aid, ents) for aid, ents in sorted(by_applicant.items())
        )
        if self.profiles != expected_profiles:
            raise ValueError("profiles do not match entries")

    def profile_for(self, applicant_id: str) -> Optional[ApplicantProfile]:
        for p in self.profiles:
            if p.applicant_id == applicant_id:
                return p
        return None

    def to_markdown(self) -> str:
        lines = [
            "# Shared Applicant Registry",
            "",
            f"**Entries:** {self.entry_count} | **Applicants:** {len(self.profiles)} | **Registry hash:** `{self.registry_hash[:16]}`…",
            "",
            "| Applicant | Federations | Worst Trust | Best Trust | Mean Trust | Max Rejection | Max Cornered | Min Fidelity |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for p in self.profiles:
            lines.append(
                f"| `{p.applicant_id}` | {p.federation_count} | "
                f"{p.worst_compounded_trust:.3f} | {p.best_compounded_trust:.3f} | "
                f"{p.mean_compounded_trust:.3f} | {p.max_rejection_ratio:.3f} | "
                f"{p.max_cornered_ratio:.3f} | {p.min_replay_fidelity:.3f} |"
            )
        if not self.profiles:
            lines.append("| *(empty)* | | | | | | | |")
        lines.append("")
        return "\n".join(lines)


# —— verifier ——


class SharedApplicantRegistryVerifier:
    """Recomputes registry and profile hashes to verify integrity."""

    @staticmethod
    def verify(registry: SharedApplicantRegistry) -> bool:
        try:
            _ = SharedApplicantRegistry(
                entries=registry.entries,
                profiles=registry.profiles,
                registry_hash=registry.registry_hash,
                entry_count=registry.entry_count,
            )
            return True
        except ValueError:
            return False


# —— hash helpers ——


def _entry_hash(
    federation_id: str,
    applicant_id: str,
    compounded_trust: float,
    rejection_ratio: float,
    cornered_ratio: float,
    replay_fidelity: float,
    sealed_at: str,
) -> str:
    payload = json.dumps(
        {
            "federation_id": federation_id,
            "applicant_id": applicant_id,
            "compounded_trust": compounded_trust,
            "rejection_ratio": rejection_ratio,
            "cornered_ratio": cornered_ratio,
            "replay_fidelity": replay_fidelity,
            "sealed_at": sealed_at,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _registry_hash(entries: Sequence[FederationTrustEntry]) -> str:
    payload = json.dumps(
        [e.entry_hash for e in sorted(entries, key=lambda x: (x.applicant_id, x.federation_id))],
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _build_profile(applicant_id: str, entries: List[FederationTrustEntry]) -> ApplicantProfile:
    trusts = [e.compounded_trust for e in entries]
    return ApplicantProfile(
        applicant_id=applicant_id,
        federation_count=len(entries),
        worst_compounded_trust=min(trusts),
        best_compounded_trust=max(trusts),
        mean_compounded_trust=sum(trusts) / len(trusts),
        max_rejection_ratio=max(e.rejection_ratio for e in entries),
        max_cornered_ratio=max(e.cornered_ratio for e in entries),
        min_replay_fidelity=min(e.replay_fidelity for e in entries),
        registry_hash="",
    )


# fix ApplicantProfile construction: registry_hash filled after


def build_registry(entries: Sequence[FederationTrustEntry]) -> SharedApplicantRegistry:
    """Build a sealed registry from a sequence of federation trust entries."""
    # deduplicate by (applicant_id, federation_id)
    seen: Set[Tuple[str, str]] = set()
    unique: List[FederationTrustEntry] = []
    for e in entries:
        key = (e.applicant_id, e.federation_id)
        if key in seen:
            raise ValueError(f"duplicate entry for applicant {e.applicant_id} federation {e.federation_id}")
        seen.add(key)
        unique.append(e)
    unique_t = tuple(sorted(unique, key=lambda x: (x.applicant_id, x.federation_id)))
    by_applicant: Dict[str, List[FederationTrustEntry]] = defaultdict_list()
    for e in unique_t:
        by_applicant.setdefault(e.applicant_id, []).append(e)
    profiles: List[ApplicantProfile] = []
    for aid in sorted(by_applicant.keys()):
        ents = by_applicant[aid]
        trusts = [e.compounded_trust for e in ents]
        profiles.append(
            ApplicantProfile(
                applicant_id=aid,
                federation_count=len(ents),
                worst_compounded_trust=min(trusts),
                best_compounded_trust=max(trusts),
                mean_compounded_trust=sum(trusts) / len(trusts),
                max_rejection_ratio=max(e.rejection_ratio for e in ents),
                max_cornered_ratio=max(e.cornered_ratio for e in ents),
                min_replay_fidelity=min(e.replay_fidelity for e in ents),
                registry_hash="pending",
            )
        )
    # profiles hash is derived from the registry hash for binding
    reg_hash = _registry_hash(unique_t)
    bound_profiles = tuple(
        ApplicantProfile(
            applicant_id=p.applicant_id,
            federation_count=p.federation_count,
            worst_compounded_trust=p.worst_compounded_trust,
            best_compounded_trust=p.best_compounded_trust,
            mean_compounded_trust=p.mean_compounded_trust,
            max_rejection_ratio=p.max_rejection_ratio,
            max_cornered_ratio=p.max_cornered_ratio,
            min_replay_fidelity=p.min_replay_fidelity,
            registry_hash=reg_hash,
        )
        for p in profiles
    )
    return SharedApplicantRegistry(
        entries=unique_t,
        profiles=bound_profiles,
        registry_hash=reg_hash,
        entry_count=len(unique_t),
    )


class defaultdict_list(dict):
    """Minimal defaultdict(list) stand-in."""

    def __missing__(self, key):
        self[key] = []
        return self[key]
