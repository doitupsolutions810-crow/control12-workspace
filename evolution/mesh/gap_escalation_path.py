"""Gap escalation path: coverage-gap flags auto-escalate review-required border applicants to chamber review.

When a review-required applicant (composite trust below 70%) also carries an active
coverage-gap flag from the cache-miss signal, the border does not wait for a local
query to discover the hole. The gap escalates automatically to mandatory chamber
review, sealed as its own precedent.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class EscalationStatus(Enum):
    NO_ESCALATION = "no_escalation"
    GAP_ESCALATED = "gap_escalated"
    CHAMBER_REVIEW_REQUIRED = "chamber_review_required"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class TrustBandInput:
    applicant_id: str
    composite_trust: float
    review_required: bool

    def __post_init__(self) -> None:
        if not self.applicant_id:
            raise ValueError("applicant_id must be non-empty")
        if not 0.0 <= self.composite_trust <= 1.0:
            raise ValueError("composite_trust must be in [0, 1]")


@dataclass(frozen=True)
class CoverageGapInput:
    applicant_id: str
    gap_flagged: bool
    querying_mesh_count: int

    def __post_init__(self) -> None:
        if not self.applicant_id:
            raise ValueError("applicant_id must be non-empty")
        if self.querying_mesh_count < 0:
            raise ValueError("querying_mesh_count must be non-negative")


@dataclass(frozen=True)
class GapEscalationReading:
    applicant_id: str
    status: EscalationStatus
    trust_band: str
    gap_active: bool
    querying_mesh_count: int
    escalation_rationale: str
    reading_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "applicant_id": self.applicant_id,
            "status": self.status.value,
            "trust_band": self.trust_band,
            "gap_active": self.gap_active,
            "querying_mesh_count": self.querying_mesh_count,
            "escalation_rationale": self.escalation_rationale,
            "reading_hash": self.reading_hash,
        }


class GapEscalationPath:
    """Evaluates whether a coverage-gap flag escalates a review-required applicant."""

    REVIEW_THRESHOLD = 0.70
    GAP_MESH_MINIMUM = 2

    def __init__(
        self,
        trust_input: TrustBandInput,
        gap_input: CoverageGapInput,
    ) -> None:
        if trust_input.applicant_id != gap_input.applicant_id:
            raise ValueError("trust and gap inputs must reference the same applicant")
        self.trust_input = trust_input
        self.gap_input = gap_input

    def evaluate(self) -> GapEscalationReading:
        trust = self.trust_input.composite_trust
        gap = self.gap_input.gap_flagged
        meshes = self.gap_input.querying_mesh_count

        if trust >= self.REVIEW_THRESHOLD:
            status = EscalationStatus.NO_ESCALATION
            band = "full_or_standard"
            rationale = "Composite trust at or above review threshold; no escalation."
        elif gap and meshes >= self.GAP_MESH_MINIMUM:
            status = EscalationStatus.CHAMBER_REVIEW_REQUIRED
            band = "review_required_escalated"
            rationale = (
                f"Review-required applicant with active coverage gap across "
                f"{meshes} meshes; auto-escalated to chamber review."
            )
        elif trust < self.REVIEW_THRESHOLD:
            status = EscalationStatus.GAP_ESCALATED
            band = "review_required"
            rationale = (
                "Review-required applicant; gap flag present but below mesh "
                "minimum for auto-escalation. Standard review path."
            )
        else:
            status = EscalationStatus.BLOCKED
            band = "blocked"
            rationale = "Unexpected state."

        reading_hash = self._seal(status, band, gap, meshes, rationale)
        return GapEscalationReading(
            applicant_id=self.trust_input.applicant_id,
            status=status,
            trust_band=band,
            gap_active=gap,
            querying_mesh_count=meshes,
            escalation_rationale=rationale,
            reading_hash=reading_hash,
        )

    def _seal(
        self,
        status: EscalationStatus,
        band: str,
        gap: bool,
        meshes: int,
        rationale: str,
    ) -> str:
        payload = {
            "applicant_id": self.trust_input.applicant_id,
            "composite_trust": self.trust_input.composite_trust,
            "review_required": self.trust_input.review_required,
            "status": status.value,
            "trust_band": band,
            "gap_active": gap,
            "querying_mesh_count": meshes,
            "escalation_rationale": rationale,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class GapEscalationVerifier:
    """Verifies a GapEscalationReading against its inputs."""

    @staticmethod
    def verify(
        trust_input: TrustBandInput,
        gap_input: CoverageGapInput,
        reading: GapEscalationReading,
    ) -> bool:
        path = GapEscalationPath(trust_input, gap_input)
        recomputed = path.evaluate()
        return recomputed.reading_hash == reading.reading_hash


class GapEscalationMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the audit page."""

    @staticmethod
    def render(reading: GapEscalationReading) -> str:
        lines = [
            "# Gap Escalation Reading",
            "",
            f"- **Applicant:** {reading.applicant_id}",
            f"- **Status:** {reading.status.value}",
            f"- **Trust band:** {reading.trust_band}",
            f"- **Gap active:** {reading.gap_active}",
            f"- **Querying meshes:** {reading.querying_mesh_count}",
            f"- **Rationale:** {reading.escalation_rationale}",
            f"- **Reading hash:** {reading.reading_hash[:16]}...",
        ]
        return "\n".join(lines)
