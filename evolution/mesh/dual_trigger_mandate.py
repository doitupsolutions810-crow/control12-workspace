"""Dual-trigger mandate weighting for steward elections.

Extends the silence-triggered mandate so a steward election triggered by
either chamber silence or unwitnessed polling cycles weights candidates
toward restoring both dimensions of preamble health.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Optional


CHAMBER_SILENCE_WEIGHT = 0.35
UNWITNESSED_CYCLE_WEIGHT = 0.35
CONTINUATION_BASE = 0.30


class DualTriggerMandateError(Exception):
    """Raised when dual-trigger mandate inputs are invalid."""


@dataclass(frozen=True)
class SilenceFlag:
    """A chamber-silence flag from the ratification-gap signal."""
    active: bool
    silence_duration: float
    median_gap: float

    def __post_init__(self):
        if self.silence_duration < 0:
            raise DualTriggerMandateError("silence_duration must be non-negative")
        if self.median_gap < 0:
            raise DualTriggerMandateError("median_gap must be non-negative")


@dataclass(frozen=True)
class UnwitnessedCycleFlag:
    """An unwitnessed-cycle flag from the polling loop."""
    active: bool
    consecutive_unwitnessed: int
    total_cycles: int

    def __post_init__(self):
        if self.consecutive_unwitnessed < 0:
            raise DualTriggerMandateError("consecutive_unwitnessed must be non-negative")
        if self.total_cycles < 0:
            raise DualTriggerMandateError("total_cycles must be non-negative")
        if self.consecutive_unwitnessed > self.total_cycles:
            raise DualTriggerMandateError(
                "consecutive_unwitnessed cannot exceed total_cycles"
            )


@dataclass(frozen=True)
class StewardCandidate:
    """A candidate in the steward election."""
    candidate_id: str
    reengagement_score: float
    polling_restoration_score: float
    continuation_score: float

    def __post_init__(self):
        if not self.candidate_id:
            raise DualTriggerMandateError("candidate_id must be non-empty")
        for name, val in (
            ("reengagement_score", self.reengagement_score),
            ("polling_restoration_score", self.polling_restoration_score),
            ("continuation_score", self.continuation_score),
        ):
            if not 0.0 <= val <= 1.0:
                raise DualTriggerMandateError(f"{name} must be in [0, 1]")


@dataclass(frozen=True)
class WeightedCandidate:
    """A candidate with mandate-adjusted scores."""
    candidate_id: str
    base_score: float
    adjusted_score: float
    reengagement_contribution: float
    polling_contribution: float
    continuation_contribution: float


@dataclass(frozen=True)
class DualTriggerMandateReading:
    """Sealed reading of the dual-trigger mandate application."""
    chamber_silence_active: bool
    unwitnessed_cycles_active: bool
    weighted_candidates: tuple
    ranking: tuple
    seal_hash: str
    mandate_applied: bool

    def to_dict(self) -> dict:
        return {
            "chamber_silence_active": self.chamber_silence_active,
            "unwitnessed_cycles_active": self.unwitnessed_cycles_active,
            "weighted_candidates": [
                {
                    "candidate_id": wc.candidate_id,
                    "base_score": wc.base_score,
                    "adjusted_score": wc.adjusted_score,
                    "reengagement_contribution": wc.reengagement_contribution,
                    "polling_contribution": wc.polling_contribution,
                    "continuation_contribution": wc.continuation_contribution,
                }
                for wc in self.weighted_candidates
            ],
            "ranking": list(self.ranking),
            "seal_hash": self.seal_hash,
            "mandate_applied": self.mandate_applied,
        }


class DualTriggerMandate:
    """Applies dual-trigger weighting to steward election candidates."""

    def __init__(
        self,
        silence_flag: SilenceFlag,
        unwitnessed_flag: UnwitnessedCycleFlag,
        candidates: tuple,
    ):
        if not isinstance(candidates, tuple) or len(candidates) == 0:
            raise DualTriggerMandateError("candidates must be a non-empty tuple")
        seen = set()
        for c in candidates:
            if not isinstance(c, StewardCandidate):
                raise DualTriggerMandateError("all candidates must be StewardCandidate")
            if c.candidate_id in seen:
                raise DualTriggerMandateError(f"duplicate candidate: {c.candidate_id}")
            seen.add(c.candidate_id)
        self.silence_flag = silence_flag
        self.unwitnessed_flag = unwitnessed_flag
        self.candidates = candidates
        self._mandate_applied = silence_flag.active or unwitnessed_flag.active

    def evaluate(self) -> DualTriggerMandateReading:
        weighted = []
        for c in self.candidates:
            if self._mandate_applied:
                reengagement_contrib = (
                    CHAMBER_SILENCE_WEIGHT * c.reengagement_score
                    if self.silence_flag.active
                    else 0.0
                )
                polling_contrib = (
                    UNWITNESSED_CYCLE_WEIGHT * c.polling_restoration_score
                    if self.unwitnessed_flag.active
                    else 0.0
                )
                continuation_contrib = CONTINUATION_BASE * c.continuation_score
                adjusted = reengagement_contrib + polling_contrib + continuation_contrib
            else:
                reengagement_contrib = 0.0
                polling_contrib = 0.0
                continuation_contrib = c.continuation_score
                adjusted = c.continuation_score
            weighted.append(
                WeightedCandidate(
                    candidate_id=c.candidate_id,
                    base_score=c.continuation_score,
                    adjusted_score=adjusted,
                    reengagement_contribution=reengagement_contrib,
                    polling_contribution=polling_contrib,
                    continuation_contribution=continuation_contrib,
                )
            )
        ranking = tuple(
            wc.candidate_id
            for wc in sorted(weighted, key=lambda w: (-w.adjusted_score, w.candidate_id))
        )
        payload = json.dumps(self._seal_payload(weighted), sort_keys=True)
        seal_hash = hashlib.sha256(payload.encode()).hexdigest()
        return DualTriggerMandateReading(
            chamber_silence_active=self.silence_flag.active,
            unwitnessed_cycles_active=self.unwitnessed_flag.active,
            weighted_candidates=tuple(weighted),
            ranking=ranking,
            seal_hash=seal_hash,
            mandate_applied=self._mandate_applied,
        )

    @staticmethod
    def _seal_payload(weighted: list) -> dict:
        return {
            "weighted_candidates": [
                {
                    "candidate_id": wc.candidate_id,
                    "base_score": wc.base_score,
                    "adjusted_score": wc.adjusted_score,
                    "reengagement_contribution": wc.reengagement_contribution,
                    "polling_contribution": wc.polling_contribution,
                    "continuation_contribution": wc.continuation_contribution,
                }
                for wc in weighted
            ]
        }


class DualTriggerMandateVerifier:
    """Verifies a DualTriggerMandateReading seal."""

    @staticmethod
    def verify(reading: DualTriggerMandateReading) -> bool:
        recomputed = hashlib.sha256(
            json.dumps(
                DualTriggerMandate._seal_payload(list(reading.weighted_candidates)),
                sort_keys=True,
            ).encode()
        ).hexdigest()
        return recomputed == reading.seal_hash


class DualTriggerMandateMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the dual-trigger mandate."""

    @staticmethod
    def render(reading: DualTriggerMandateReading) -> str:
        lines = [
            "# Dual-Trigger Mandate Reading",
            "",
            f"- Chamber silence active: {reading.chamber_silence_active}",
            f"- Unwitnessed cycles active: {reading.unwitnessed_cycles_active}",
            f"- Mandate applied: {reading.mandate_applied}",
            f"- Seal hash: {reading.seal_hash[:16]}...",
            "",
            "| Candidate | Base | Adjusted | Re-engagement | Polling | Continuation |",
            "|---|---|---|---|---|---|",
        ]
        for wc in reading.weighted_candidates:
            lines.append(
                f"| {wc.candidate_id} | {wc.base_score:.2f} | "
                f"{wc.adjusted_score:.2f} | {wc.reengagement_contribution:.2f} | "
                f"{wc.polling_contribution:.2f} | {wc.continuation_contribution:.2f} |"
            )
        lines.append("")
        lines.append(f"**Ranking:** {', '.join(reading.ranking)}")
        return "\n".join(lines)
