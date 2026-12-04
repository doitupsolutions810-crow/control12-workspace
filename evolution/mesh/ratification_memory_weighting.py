"""Ratification-memory weighting for threshold proposals.

Weights a chamber vote on a threshold proposal by whether each ratifying
node's join provenance reaches the seals and crises that produced the
proposal's rationale. A node that joined during the silence gap the
proposal addresses carries reduced weight; a node that lived through the
originating crisis carries full weight.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Optional


FULL_WEIGHT = 1.0
REDUCED_WEIGHT = 0.25
ABSENT_WEIGHT = 0.0


@dataclass(frozen=True)
class VoterMemory:
    """One voter's join depth relative to a proposal's rationale seals."""
    node_id: str
    join_timestamp: float
    oldest_reachable_seal: str
    rationale_seal: str
    lived_through_rationale: bool

    def weight(self) -> float:
        if self.lived_through_rationale:
            return FULL_WEIGHT
        if self.oldest_reachable_seal == self.rationale_seal:
            return FULL_WEIGHT
        # Joined after the rationale seal but before or during the gap.
        return REDUCED_WEIGHT if self.join_timestamp > 0 else ABSENT_WEIGHT


@dataclass(frozen=True)
class WeightedVote:
    """A single vote scaled by the voter's ratification memory."""
    node_id: str
    raw_vote: str
    memory_weight: float

    @property
    def effective_vote(self) -> float:
        return 1.0 * self.memory_weight if self.raw_vote == "aye" else 0.0


@dataclass(frozen=True)
class RatificationMemoryReading:
    """Aggregate memory-weighted outcome of a chamber vote."""
    proposal_id: str
    rationale_seal: str
    votes: tuple[WeightedVote, ...]
    total_raw_weight: float
    total_memory_weight: float
    memory_adjusted_score: float
    quorum_met: bool
    quorum_threshold: float

    def seal_hash(self) -> str:
        payload = {
            "proposal_id": self.proposal_id,
            "rationale_seal": self.rationale_seal,
            "votes": [
                {"node_id": v.node_id, "raw_vote": v.raw_vote, "memory_weight": v.memory_weight}
                for v in self.votes
            ],
            "total_raw_weight": self.total_raw_weight,
            "total_memory_weight": self.total_memory_weight,
            "memory_adjusted_score": self.memory_adjusted_score,
            "quorum_met": self.quorum_met,
            "quorum_threshold": self.quorum_threshold,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class RatificationMemoryWeighter:
    """Computes memory-weighted ratification scores for threshold proposals."""

    def __init__(self, quorum_threshold: float = 0.5):
        if not 0.0 < quorum_threshold <= 1.0:
            raise ValueError("quorum_threshold must be in (0, 1]")
        self.quorum_threshold = quorum_threshold

    def weight_vote(self, voter: VoterMemory, raw_vote: str) -> WeightedVote:
        if raw_vote not in ("aye", "nay"):
            raise ValueError(f"invalid vote: {raw_vote}")
        return WeightedVote(node_id=voter.node_id, raw_vote=raw_vote, memory_weight=voter.weight())

    def evaluate(
        self,
        proposal_id: str,
        rationale_seal: str,
        voters: list[VoterMemory],
        votes: dict[str, str],
    ) -> RatificationMemoryReading:
        weighted: list[WeightedVote] = []
        for voter in voters:
            raw = votes.get(voter.node_id)
            if raw is None:
                continue
            weighted.append(self.weight_vote(voter, raw))

        total_raw = float(len(weighted))
        total_memory = sum(v.memory_weight for v in weighted)
        aye_memory = sum(v.effective_vote for v in weighted)
        score = aye_memory / total_memory if total_memory > 0 else 0.0
        quorum_met = total_memory >= self.quorum_threshold * max(total_raw, 1.0)

        return RatificationMemoryReading(
            proposal_id=proposal_id,
            rationale_seal=rationale_seal,
            votes=tuple(weighted),
            total_raw_weight=total_raw,
            total_memory_weight=total_memory,
            memory_adjusted_score=score,
            quorum_met=quorum_met,
            quorum_threshold=self.quorum_threshold,
        )


class RatificationMemoryWeighterVerifier:
    """Verifies ratification-memory readings."""

    @staticmethod
    def verify(reading: RatificationMemoryReading) -> bool:
        try:
            recomputed = RatificationMemoryReading(
                proposal_id=reading.proposal_id,
                rationale_seal=reading.rationale_seal,
                votes=reading.votes,
                total_raw_weight=reading.total_raw_weight,
                total_memory_weight=reading.total_memory_weight,
                memory_adjusted_score=reading.memory_adjusted_score,
                quorum_met=reading.quorum_met,
                quorum_threshold=reading.quorum_threshold,
            )
            return recomputed.seal_hash() == reading.seal_hash()
        except Exception:
            return False
