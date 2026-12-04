import hashlib
import json
from dataclasses import dataclass, field
from typing import Optional


class BriefSealError(Exception):
    pass


class BriefVerificationError(Exception):
    pass


@dataclass(frozen=True)
class HeartbeatSnapshot:
    chamber_silence_active: bool
    unwitnessed_cycles_active: bool
    consecutive_unwitnessed: int
    join_depth_truncated_count: int
    full_ancestry_count: int

    def seal_hash(self) -> str:
        payload = json.dumps(self.__dict__, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True)
class MandateSnapshot:
    chamber_silence_weight: float
    unwitnessed_cycle_weight: float
    continuation_baseline: float
    dual_trigger_active: bool

    def __post_init__(self):
        total = self.chamber_silence_weight + self.unwitnessed_cycle_weight + self.continuation_baseline
        if abs(total - 1.0) > 1e-9:
            raise BriefSealError(f"mandate weights must sum to 1.0, got {total}")
        if self.chamber_silence_weight < 0 or self.unwitnessed_cycle_weight < 0 or self.continuation_baseline < 0:
            raise BriefSealError("mandate weights must be non-negative")

    def seal_hash(self) -> str:
        payload = json.dumps(self.__dict__, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True)
class CandidateBrief:
    candidate_id: str
    continuation_score: float
    reengagement_score: float
    polling_restoration_score: float
    weighted_score: float
    rank: int

    def __post_init__(self):
        if not self.candidate_id:
            raise BriefSealError("candidate_id must be non-empty")
        if self.continuation_score < 0 or self.reengagement_score < 0 or self.polling_restoration_score < 0:
            raise BriefSealError("candidate scores must be non-negative")
        if self.rank < 1:
            raise BriefSealError("rank must be at least 1")

    def seal_hash(self) -> str:
        payload = json.dumps(self.__dict__, sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True)
class PreElectionBrief:
    election_id: str
    heartbeat: HeartbeatSnapshot
    mandate: MandateSnapshot
    candidates: tuple
    brief_hash: str = field(default="", compare=False)

    def __post_init__(self):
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
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def verify(self) -> bool:
        return self.brief_hash == self._compute_hash()


class PreElectionBriefPublisher:
    def __init__(self, brief: PreElectionBrief):
        self.brief = brief

    def publish(self) -> dict:
        if not self.brief.verify():
            raise BriefSealError("brief hash mismatch at publication")
        return {
            "election_id": self.brief.election_id,
            "brief_hash": self.brief.brief_hash,
            "heartbeat_hash": self.brief.heartbeat.seal_hash(),
            "mandate_hash": self.brief.mandate.seal_hash(),
            "candidate_count": len(self.brief.candidates),
            "chamber_silence_active": self.brief.heartbeat.chamber_silence_active,
            "unwitnessed_cycles_active": self.brief.heartbeat.unwitnessed_cycles_active,
            "dual_trigger_active": self.brief.mandate.dual_trigger_active,
            "top_candidate": self.brief.candidates[0].candidate_id if self.brief.candidates else None,
        }


class PreElectionBriefVerifier:
    @staticmethod
    def verify(brief: PreElectionBrief, expected_hash: str) -> bool:
        return brief.brief_hash == expected_hash and brief.verify()

    @staticmethod
    def verify_publication(publication: dict, brief: PreElectionBrief) -> bool:
        if publication["brief_hash"] != brief.brief_hash:
            return False
        if publication["election_id"] != brief.election_id:
            return False
        return brief.verify()


class PreElectionBriefMarkdownRenderer:
    @staticmethod
    def render(brief: PreElectionBrief) -> str:
        lines = [
            f"# Pre-Election Brief: {brief.election_id}",
            "",
            "## Heartbeat Snapshot",
            f"- Chamber silence: {'ACTIVE' if brief.heartbeat.chamber_silence_active else 'clear'}",
            f"- Unwitnessed cycles: {'ACTIVE' if brief.heartbeat.unwitnessed_cycles_active else 'clear'} (consecutive: {brief.heartbeat.consecutive_unwitnessed})",
            f"- Join-depth truncated nodes: {brief.heartbeat.join_depth_truncated_count}",
            f"- Full-ancestry nodes: {brief.heartbeat.full_ancestry_count}",
            "",
            "## Mandate Weights",
            f"- Chamber silence re-engagement: {brief.mandate.chamber_silence_weight:.0%}",
            f"- Polling restoration: {brief.mandate.unwitnessed_cycle_weight:.0%}",
            f"- Continuation baseline: {brief.mandate.continuation_baseline:.0%}",
            f"- Dual trigger: {'YES' if brief.mandate.dual_trigger_active else 'no'}",
            "",
            "## Candidate Rankings",
        ]
        for c in sorted(brief.candidates, key=lambda x: x.rank):
            lines.append(
                f"{c.rank}. {c.candidate_id} — weighted {c.weighted_score:.3f} "
                f"(continuation {c.continuation_score:.3f}, "
                f"re-engagement {c.reengagement_score:.3f}, "
                f"polling {c.polling_restoration_score:.3f})"
            )
        lines.append("")
        lines.append(f"Brief hash: {brief.brief_hash}")
        return "\n".join(lines)
