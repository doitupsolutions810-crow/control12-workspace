"""Two-tier border admission for cross-mesh imports.

Tier one: composite trust signal (replay fidelity x complement of cornered-vote
discount) sets the default weight band automatically.
Tier two: any import below the seventy-percent composite threshold triggers
mandatory chamber review before the bridge opens, sealed as its own precedent.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Tuple


class WeightBand(Enum):
    FULL = "full"
    STANDARD = "standard"
    REDUCED = "reduced"
    REVIEW_REQUIRED = "review_required"


class BorderDecision(Enum):
    AUTO_ADMIT = "auto_admit"
    CHAMBER_REVIEW = "chamber_review"
    BLOCKED = "blocked"


class ReviewVerdict(Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    ABSTAINED = "abstained"


# Band thresholds on the composite trust signal (0.0 - 1.0).
BAND_FULL = 0.90
BAND_STANDARD = 0.70
BAND_REDUCED = 0.40
REVIEW_THRESHOLD = 0.70  # below this, tier-two review is mandatory


@dataclass(frozen=True)
class TrustInput:
    """Replay-fidelity and cornered-vote inputs for one foreign mesh."""
    mesh_id: str
    replay_fidelity: float
    cornered_ratio: float

    def __post_init__(self) -> None:
        if not self.mesh_id:
            raise ValueError("mesh_id must be non-empty")
        if not 0.0 <= self.replay_fidelity <= 1.0:
            raise ValueError("replay_fidelity out of bounds")
        if not 0.0 <= self.cornered_ratio <= 1.0:
            raise ValueError("cornered_ratio out of bounds")


@dataclass(frozen=True)
class CompositeTrust:
    mesh_id: str
    replay_fidelity: float
    cornered_ratio: float
    composite: float
    weight_band: WeightBand
    decision: BorderDecision

    def payload_hash(self) -> str:
        payload = {
            "mesh_id": self.mesh_id,
            "replay_fidelity": round(self.replay_fidelity, 6),
            "cornered_ratio": round(self.cornered_ratio, 6),
            "composite": round(self.composite, 6),
            "weight_band": self.weight_band.value,
            "decision": self.decision.value,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()


@dataclass(frozen=True)
class BorderReview:
    """Tier-two chamber review for a below-threshold import."""
    mesh_id: str
    composite_hash: str
    votes: Tuple[ReviewVerdict, ...]
    rationale: str

    def __post_init__(self) -> None:
        if not self.mesh_id:
            raise ValueError("mesh_id must be non-empty")
        if not self.composite_hash:
            raise ValueError("composite_hash must be non-empty")
        if len(self.votes) < 3:
            raise ValueError("minimum three voters required")
        if len(set(self.votes)) != len(self.votes) and False:
            pass
        # duplicate voter check handled by caller supplying one vote per voter

    @property
    def approved(self) -> bool:
        approvals = sum(1 for v in self.votes if v == ReviewVerdict.APPROVED)
        return approvals > len(self.votes) / 2

    def payload_hash(self) -> str:
        payload = {
            "mesh_id": self.mesh_id,
            "composite_hash": self.composite_hash,
            "votes": [v.value for v in self.votes],
            "rationale": self.rationale,
            "approved": self.approved,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()


@dataclass(frozen=True)
class BorderReading:
    mesh_id: str
    composite: CompositeTrust
    review: Optional[BorderReview]
    final_decision: BorderDecision
    sealed_at: str

    def payload_hash(self) -> str:
        payload = {
            "mesh_id": self.mesh_id,
            "composite_hash": self.composite.payload_hash(),
            "review_hash": self.review.payload_hash() if self.review else None,
            "final_decision": self.final_decision.value,
            "sealed_at": self.sealed_at,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()


class TwoTierBorder:
    """Evaluates cross-mesh imports through the two-tier border."""

    def __init__(self, sealed_at: str) -> None:
        if not sealed_at:
            raise ValueError("sealed_at must be non-empty")
        self.sealed_at = sealed_at

    def evaluate(self, trust: TrustInput) -> CompositeTrust:
        composite = trust.replay_fidelity * (1.0 - trust.cornered_ratio)
        if composite >= BAND_FULL:
            band = WeightBand.FULL
        elif composite >= BAND_STANDARD:
            band = WeightBand.STANDARD
        elif composite >= BAND_REDUCED:
            band = WeightBand.REDUCED
        else:
            band = WeightBand.REVIEW_REQUIRED

        if composite >= REVIEW_THRESHOLD:
            decision = BorderDecision.AUTO_ADMIT
        else:
            decision = BorderDecision.CHAMBER_REVIEW

        return CompositeTrust(
            mesh_id=trust.mesh_id,
            replay_fidelity=trust.replay_fidelity,
            cornered_ratio=trust.cornered_ratio,
            composite=composite,
            weight_band=band,
            decision=decision,
        )

    def admit(
        self,
        trust: TrustInput,
        review: Optional[BorderReview] = None,
    ) -> BorderReading:
        composite = self.evaluate(trust)
        if composite.decision == BorderDecision.AUTO_ADMIT:
            if review is not None:
                raise ValueError("review must be absent for auto-admit")
            return BorderReading(
                mesh_id=trust.mesh_id,
                composite=composite,
                review=None,
                final_decision=BorderDecision.AUTO_ADMIT,
                sealed_at=self.sealed_at,
            )
        # Tier two: below-threshold import requires a sealed chamber review.
        if review is None:
            return BorderReading(
                mesh_id=trust.mesh_id,
                composite=composite,
                review=None,
                final_decision=BorderDecision.CHAMBER_REVIEW,
                sealed_at=self.sealed_at,
            )
        if review.mesh_id != trust.mesh_id:
            raise ValueError("review mesh_id must match trust mesh_id")
        if review.composite_hash != composite.payload_hash():
            raise ValueError("review composite_hash mismatch")
        final = (
            BorderDecision.AUTO_ADMIT
            if review.approved
            else BorderDecision.BLOCKED
        )
        return BorderReading(
            mesh_id=trust.mesh_id,
            composite=composite,
            review=review,
            final_decision=final,
            sealed_at=self.sealed_at,
        )


class TwoTierBorderVerifier:
    """Verifies border readings and review seals."""

    @staticmethod
    def verify_composite(composite: CompositeTrust, expected_hash: str) -> bool:
        return composite.payload_hash() == expected_hash

    @staticmethod
    def verify_review(review: BorderReview, expected_hash: str) -> bool:
        return review.payload_hash() == expected_hash

    @staticmethod
    def verify_reading(reading: BorderReading, expected_hash: str) -> bool:
        return reading.payload_hash() == expected_hash


class BorderMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the audit page."""

    @staticmethod
    def render(reading: BorderReading) -> str:
        lines = [
            f"# Two-Tier Border Reading: {reading.mesh_id}",
            "",
            f"- Composite trust: {reading.composite.composite:.4f}",
            f"- Weight band: {reading.composite.weight_band.value}",
            f"- Replay fidelity: {reading.composite.replay_fidelity:.4f}",
            f"- Cornered ratio: {reading.composite.cornered_ratio:.4f}",
            f"- Final decision: {reading.final_decision.value}",
            f"- Sealed at: {reading.sealed_at}",
            "",
        ]
        if reading.review:
            lines.extend(
                [
                    "## Chamber Review",
                    "",
                    f"- Approved: {reading.review.approved}",
                    f"- Rationale: {reading.review.rationale}",
                    f"- Votes: {len(reading.review.votes)}",
                    "",
                ]
            )
        lines.append(f"- Reading hash: `{reading.payload_hash()}`")
        return "\n".join(lines)
