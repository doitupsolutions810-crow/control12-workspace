"""Four-axis pre-election brief: chamber silence, join-depth truncation,
unwitnessed cycles, and network-layer silence in one sealed health portrait.

Extends PreElectionBrief with a FourthAxisHeartbeat binding the fourth axis —
network-layer silence from the gossip protocol — alongside the existing three.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Sequence, Tuple

from pre_election_brief import (
    BriefSealError,
    CandidateBrief,
    HeartbeatSnapshot,
    MandateSnapshot,
    PreElectionBrief,
    PreElectionBriefMarkdownRenderer,
    PreElectionBriefPublisher,
    PreElectionBriefVerifier,
)
from dual_trigger_mandate import DualTriggerMandateReading


def _canon(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class FourthAxisHeartbeat:
    """The fourth axis: network-layer silence from gossip digests."""

    network_silence_active: bool
    last_digest_age_seconds: float
    missed_digest_cycles: int

    def __post_init__(self) -> None:
        if self.last_digest_age_seconds < 0:
            raise BriefSealError("last_digest_age_seconds must be non-negative")
        if self.missed_digest_cycles < 0:
            raise BriefSealError("missed_digest_cycles must be non-negative")

    def seal_hash(self) -> str:
        return _sha256(_canon(self.__dict__.copy()))


@dataclass(frozen=True)
class FourAxisHeartbeat:
    """All four silence axes bound together."""

    chamber_silence_active: bool
    unwitnessed_cycles_active: bool
    consecutive_unwitnessed: int
    join_depth_truncated_count: int
    full_ancestry_count: int
    network_silence_active: bool
    last_digest_age_seconds: float
    missed_digest_cycles: int

    def __post_init__(self) -> None:
        if self.consecutive_unwitnessed < 0:
            raise BriefSealError("consecutive_unwitnessed must be non-negative")
        if self.join_depth_truncated_count < 0:
            raise BriefSealError("join_depth_truncated_count must be non-negative")
        if self.full_ancestry_count < 0:
            raise BriefSealError("full_ancestry_count must be non-negative")
        if self.last_digest_age_seconds < 0:
            raise BriefSealError("last_digest_age_seconds must be non-negative")
        if self.missed_digest_cycles < 0:
            raise BriefSealError("missed_digest_cycles must be non-negative")

    def seal_hash(self) -> str:
        return _sha256(_canon(self.__dict__.copy()))

    @property
    def any_axis_active(self) -> bool:
        return (
            self.chamber_silence_active
            or self.unwitnessed_cycles_active
            or self.network_silence_active
        )


@dataclass(frozen=True)
class FourAxisBrief:
    """Pre-election brief extended with the fourth axis."""

    election_id: str
    heartbeat: FourAxisHeartbeat
    mandate: MandateSnapshot
    candidates: tuple
    brief_hash: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        if not self.election_id:
            raise BriefSealError("election_id must be non-empty")
        if len(self.candidates) < 1:
            raise BriefSealError("at least one candidate required")
        ids = [c.candidate_id for c in self.candidates]
        if len(ids) != len(set(ids)):
            raise BriefSealError("duplicate candidate_id in brief")
        ranks = [c.rank for c in self.candidates]
        if sorted(ranks) != list(range(1, len(ranks) + 1)):
            raise BriefSealError("candidate ranks must be contiguous starting at 1")
        object.__setattr__(self, "brief_hash", self._compute_hash())

    def _compute_hash(self) -> str:
        payload = {
            "election_id": self.election_id,
            "heartbeat_hash": self.heartbeat.seal_hash(),
            "mandate_hash": self.mandate.seal_hash(),
            "candidates": sorted([c.seal_hash() for c in self.candidates]),
        }
        return _sha256(_canon(payload))

    def verify(self) -> bool:
        return self.brief_hash == self._compute_hash()

    def to_base_brief(self) -> PreElectionBrief:
        """Project back to the three-axis base brief."""
        base_heartbeat = HeartbeatSnapshot(
            chamber_silence_active=self.heartbeat.chamber_silence_active,
            unwitnessed_cycles_active=self.heartbeat.unwitnessed_cycles_active,
            consecutive_unwitnessed=self.heartbeat.consecutive_unwitnessed,
            join_depth_truncated_count=self.heartbeat.join_depth_truncated_count,
            full_ancestry_count=self.heartbeat.full_ancestry_count,
        )
        return PreElectionBrief(
            election_id=self.election_id,
            heartbeat=base_heartbeat,
            mandate=self.mandate,
            candidates=self.candidates,
        )


class FourAxisBriefComposer:
    """Composes a FourAxisBrief from a base brief and fourth-axis reading."""

    def __init__(
        self,
        base_brief: PreElectionBrief,
        fourth_axis: FourthAxisHeartbeat,
        mandate_reading: Optional[DualTriggerMandateReading] = None,
    ) -> None:
        self._base = base_brief
        self._fourth = fourth_axis
        self._mandate_reading = mandate_reading

    def compose(self) -> FourAxisBrief:
        combined = FourAxisHeartbeat(
            chamber_silence_active=self._base.heartbeat.chamber_silence_active,
            unwitnessed_cycles_active=self._base.heartbeat.unwitnessed_cycles_active,
            consecutive_unwitnessed=self._base.heartbeat.consecutive_unwitnessed,
            join_depth_truncated_count=self._base.heartbeat.join_depth_truncated_count,
            full_ancestry_count=self._base.heartbeat.full_ancestry_count,
            network_silence_active=self._fourth.network_silence_active,
            last_digest_age_seconds=self._fourth.last_digest_age_seconds,
            missed_digest_cycles=self._fourth.missed_digest_cycles,
        )
        return FourAxisBrief(
            election_id=self._base.election_id,
            heartbeat=combined,
            mandate=self._base.mandate,
            candidates=self._base.candidates,
        )


class FourAxisBriefVerifier:
    """Verifies a FourAxisBrief seal independently."""

    @staticmethod
    def verify(brief: FourAxisBrief) -> bool:
        return brief.verify()

    @staticmethod
    def verify_matches_base(brief: FourAxisBrief, base: PreElectionBrief) -> bool:
        projected = brief.to_base_brief()
        return projected.brief_hash == base.brief_hash


class FourAxisBriefMarkdownRenderer:
    """Zero-JavaScript markdown with a Network Silence section."""

    @staticmethod
    def render(brief: FourAxisBrief) -> str:
        base_md = PreElectionBriefMarkdownRenderer.render(brief.to_base_brief())
        lines = base_md.split("\n")
        # Insert network silence section before the brief hash line
        insert_at = len(lines) - 1
        section = [
            "",
            "## Network Silence (Fourth Axis)",
            f"- Network silence: {'ACTIVE' if brief.heartbeat.network_silence_active else 'clear'}",
            f"- Last digest age: {brief.heartbeat.last_digest_age_seconds:.0f}s",
            f"- Missed digest cycles: {brief.heartbeat.missed_digest_cycles}",
        ]
        lines[insert_at:insert_at] = section
        lines.append(f"Four-axis brief hash: {brief.brief_hash}")
        return "\n".join(lines)
