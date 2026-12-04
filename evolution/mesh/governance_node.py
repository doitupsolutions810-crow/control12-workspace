from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class AmendmentStatus(str, Enum):
    PROPOSED = "proposed"
    DELIBERATING = "deliberating"
    RATIFIED = "ratified"
    REJECTED = "rejected"


@dataclass(frozen=True)
class PreambleAmendment:
    amendment_id: str
    proposer_mesh: str
    clause_target: str
    proposed_text: str
    rationale: str
    proposed_at: str

    @property
    def amendment_hash(self) -> str:
        payload = {
            "amendment_id": self.amendment_id,
            "proposer_mesh": self.proposer_mesh,
            "clause_target": self.clause_target,
            "proposed_text": self.proposed_text,
            "rationale": self.rationale,
            "proposed_at": self.proposed_at,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class DeliberationVote:
    voter_mesh: str
    vote: str  # "accept", "reject", "abstain"
    rationale: str
    voted_at: str

    @property
    def vote_hash(self) -> str:
        payload = {
            "voter_mesh": self.voter_mesh,
            "vote": self.vote,
            "rationale": self.rationale,
            "voted_at": self.voted_at,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class RatificationReading:
    amendment_hash: str
    status: AmendmentStatus
    accept_count: int
    reject_count: int
    abstain_count: int
    quorum_met: bool
    sealed_at: str

    @property
    def reading_hash(self) -> str:
        payload = {
            "amendment_hash": self.amendment_hash,
            "status": self.status.value,
            "accept_count": self.accept_count,
            "reject_count": self.reject_count,
            "abstain_count": self.abstain_count,
            "quorum_met": self.quorum_met,
            "sealed_at": self.sealed_at,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class GovernanceNodeError(Exception):
    pass


class GovernanceNode:
    QUORUM_FRACTION = 0.5
    MIN_VOTERS = 3

    def __init__(self, ratified_meshes: list[str]):
        if len(ratified_meshes) < self.MIN_VOTERS:
            raise GovernanceNodeError(f"minimum {self.MIN_VOTERS} ratified meshes required")
        self._meshes = list(ratified_meshes)
        self._seen_voters: set[str] = set()

    def deliberate(self, amendment: PreambleAmendment, votes: list[DeliberationVote], sealed_at: str) -> RatificationReading:
        if not votes:
            raise GovernanceNodeError("no votes cast")
        for v in votes:
            if v.voter_mesh not in self._meshes:
                raise GovernanceNodeError(f"non-ratified voter: {v.voter_mesh}")
            if v.voter_mesh in self._seen_voters:
                raise GovernanceNodeError(f"duplicate voter: {v.voter_mesh}")
            self._seen_voters.add(v.voter_mesh)
            if v.vote not in ("accept", "reject", "abstain"):
                raise GovernanceNodeError(f"invalid vote: {v.vote}")
        accept = sum(1 for v in votes if v.vote == "accept")
        reject = sum(1 for v in votes if v.vote == "reject")
        abstain = sum(1 for v in votes if v.vote == "abstain")
        quorum_met = accept >= (len(self._meshes) * self.QUORUM_FRACTION)
        if accept > reject and quorum_met:
            status = AmendmentStatus.RATIFIED
        elif reject >= accept:
            status = AmendmentStatus.REJECTED
        else:
            status = AmendmentStatus.DELIBERATING
        return RatificationReading(
            amendment_hash=amendment.amendment_hash,
            status=status,
            accept_count=accept,
            reject_count=reject,
            abstain_count=abstain,
            quorum_met=quorum_met,
            sealed_at=sealed_at,
        )


class GovernanceNodeVerifier:
    @staticmethod
    def verify(reading: RatificationReading, amendment: PreambleAmendment) -> bool:
        return reading.amendment_hash == amendment.amendment_hash
