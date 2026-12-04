"""Gateway-opening ratification path.

The chamber votes to accept or reject a preemptive migration gateway
opening before it fires, so the federation's most consequential mobility
decision carries the same deliberative weight as any threshold amendment.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class RatificationVerdict(Enum):
    ACCEPT = "accept"
    REJECT = "reject"
    ABSTAIN = "abstain"


class RatificationStatus(Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    EXPIRED = "expired"


@dataclass(frozen=True)
class GatewayOpeningProposal:
    """A proposed preemptive gateway opening awaiting chamber ratification."""
    proposal_id: str
    erosion_signal_hash: str
    severity: str
    gateway_window_hours: int
    federation_id: str
    proposed_at: str

    def __post_init__(self) -> None:
        if not self.proposal_id:
            raise ValueError("proposal_id must be non-empty")
        if not self.erosion_signal_hash:
            raise ValueError("erosion_signal_hash must be non-empty")
        if self.gateway_window_hours <= 0:
            raise ValueError("gateway_window_hours must be positive")
        if not self.federation_id:
            raise ValueError("federation_id must be non-empty")


@dataclass(frozen=True)
class ChamberVote:
    """A single chamber member's vote on a gateway-opening proposal."""
    voter_id: str
    verdict: RatificationVerdict
    rationale_hash: str

    def __post_init__(self) -> None:
        if not self.voter_id:
            raise ValueError("voter_id must be non-empty")
        if not self.rationale_hash:
            raise ValueError("rationale_hash must be non-empty")


@dataclass(frozen=True)
class RatificationReading:
    """Sealed result of a gateway-opening ratification."""
    proposal_id: str
    status: RatificationStatus
    accept_count: int
    reject_count: int
    abstain_count: int
    quorum_met: bool
    reading_hash: str
    votes: tuple[ChamberVote, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "status": self.status.value,
            "accept_count": self.accept_count,
            "reject_count": self.reject_count,
            "abstain_count": self.abstain_count,
            "quorum_met": self.quorum_met,
            "reading_hash": self.reading_hash,
            "votes": [
                {
                    "voter_id": v.voter_id,
                    "verdict": v.verdict.value,
                    "rationale_hash": v.rationale_hash,
                }
                for v in self.votes
            ],
        }


class GatewayOpeningRatifier:
    """Ratifies or rejects a preemptive gateway opening via chamber vote."""

    def __init__(
        self,
        quorum_fraction: float = 0.5,
        min_voters: int = 3,
    ) -> None:
        if not (0.0 < quorum_fraction <= 1.0):
            raise ValueError("quorum_fraction must be in (0, 1]")
        if min_voters < 1:
            raise ValueError("min_voters must be at least 1")
        self.quorum_fraction = quorum_fraction
        self.min_voters = min_voters

    def ratify(
        self,
        proposal: GatewayOpeningProposal,
        votes: list[ChamberVote],
    ) -> RatificationReading:
        if len(votes) < self.min_voters:
            raise ValueError(
                f"need at least {self.min_voters} voters, got {len(votes)}"
            )
        voter_ids = [v.voter_id for v in votes]
        if len(set(voter_ids)) != len(voter_ids):
            raise ValueError("duplicate voter_id in votes")

        accept = sum(1 for v in votes if v.verdict == RatificationVerdict.ACCEPT)
        reject = sum(1 for v in votes if v.verdict == RatificationVerdict.REJECT)
        abstain = sum(1 for v in votes if v.verdict == RatificationVerdict.ABSTAIN)
        total = len(votes)
        quorum_met = accept >= total * self.quorum_fraction

        if accept > reject and quorum_met:
            status = RatificationStatus.ACCEPTED
        elif reject >= accept:
            status = RatificationStatus.REJECTED
        else:
            status = RatificationStatus.REJECTED

        payload = {
            "proposal_id": proposal.proposal_id,
            "erosion_signal_hash": proposal.erosion_signal_hash,
            "severity": proposal.severity,
            "gateway_window_hours": proposal.gateway_window_hours,
            "federation_id": proposal.federation_id,
            "accept_count": accept,
            "reject_count": reject,
            "abstain_count": abstain,
            "quorum_met": quorum_met,
            "votes": sorted(
                (v.voter_id, v.verdict.value, v.rationale_hash) for v in votes
            ),
        }
        reading_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()

        return RatificationReading(
            proposal_id=proposal.proposal_id,
            status=status,
            accept_count=accept,
            reject_count=reject,
            abstain_count=abstain,
            quorum_met=quorum_met,
            reading_hash=reading_hash,
            votes=tuple(votes),
        )


class GatewayOpeningRatificationVerifier:
    """Verifies a RatificationReading against its bound proposal."""

    def verify(
        self,
        proposal: GatewayOpeningProposal,
        reading: RatificationReading,
    ) -> bool:
        if reading.proposal_id != proposal.proposal_id:
            return False
        recompute = GatewayOpeningRatifier().ratify(proposal, list(reading.votes))
        return recompute.reading_hash == reading.reading_hash


def render_ratification_markdown(reading: RatificationReading) -> str:
    """Zero-JavaScript markdown renderer for the audit page."""
    lines = [
        "# Gateway-Opening Ratification",
        "",
        f"- **Proposal:** `{reading.proposal_id}`",
        f"- **Status:** {reading.status.value}",
        f"- **Accept:** {reading.accept_count} | **Reject:** {reading.reject_count} | **Abstain:** {reading.abstain_count}",
        f"- **Quorum met:** {reading.quorum_met}",
        f"- **Reading hash:** `{reading.reading_hash[:16]}...`",
        "",
        "| Voter | Verdict | Rationale |",
        "|---|---|---|",
    ]
    for v in reading.votes:
        lines.append(
            f"| {v.voter_id} | {v.verdict.value} | `{v.rationale_hash[:8]}` |"
        )
    return "\n".join(lines)
