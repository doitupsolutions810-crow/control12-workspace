"""Latency-weighted mandate: third trigger from deliberation tempo.

Extends the dual-trigger mandate so a steward election can also weight
candidaten toward tight deliberation latency on high-stakes amendments.
Chamber silence 30%, unwitnessed cycles 30%, deliberation drag 25%,
continuation base 15%.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Optional

from dual_trigger_mandate import (
    DualTriggerMandateError,
    SilenceFlag,
    StewardCandidate,
    UnwitnessedCycleFlag,
    WeightedCandidate,
)


CHAMBER_SILENCE_WEIGHT = 0.30
UNWITNESSED_CYCLE_WEIGHT = 0.30
DELIBERATION_DRAG_WEIGHT = 0.25
CONTINUATION_BASE = 0.15

DRAG_RATIO_THRESHOLD = 0.50
MAX_LATENCY_THRESHOLD_SECONDS = 72 * 3600  # 72 hours


class LatencyWeightedMandateError(Exception):
    """Raised when latency-weighted mandate inputs are invalid."""


@dataclass(frozen=True)
class DeliberationDragFlag:
    """A deliberation-drag flag from the five-axis brief tempo axis."""
    active: bool
    drag_ratio: float
    max_latency_seconds: float

    def __post_init__(self):
        if not 0.0 <= self.drag_ratio <= 1.0:
            raise LatencyWeightedMandateError("drag_ratio must be in [0, 1]")
        if self.max_latency_seconds < 0:
            raise LatencyWeightedMandateError("max_latency_seconds must be non-negative")


@dataclass(frozen=True)
class LatencyStewardCandidate(StewardCandidate):
    """A steward candidate with a latency-tightness score."""
    latency_tightness_score: float = 0.0

    def __post_init__(self):
        super().__post_init__()
        if not 0.0 <= self.latency_tightness_score <= 1.0:
            raise LatencyWeightedMandateError(
                "latency_tightness_score must be in [0, 1]"
            )


@dataclass(frozen=True)
class LatencyWeightedCandidate(WeightedCandidate):
    """A candidate with latency-weighted mandate scores."""
    drag_contribution: float = 0.0
    latency_contribution: float = 0.0


@dataclass(frozen=True)
class LatencyWeightedMandateReading:
    """Sealed reading of the latency-weighted mandate application."""
    chamber_silence_active: bool
    unwitnessed_cycles_active: bool
    deliberation_drag_active: bool
    weighted_candidates: tuple
    ranking: tuple
    seal_hash: str
    mandate_applied: bool

    def to_dict(self) -> dict:
        return {
            "chamber_silence_active": self.chamber_silence_active,
            "unwitnessed_cycles_active": self.unwitnessed_cycles_active,
            "deliberation_drag_active": self.deliberation_drag_active,
            "weighted_candidates": [
                {
                    "candidate_id": wc.candidate_id,
                    "base_score": wc.base_score,
                    "adjusted_score": wc.adjusted_score,
                    "reengagement_contribution": wc.reengagement_contribution,
                    "polling_contribution": wc.polling_contribution,
                    "continuation_contribution": wc.continuation_contribution,
                    "drag_contribution": wc.drag_contribution,
                    "latency_contribution": wc.latency_contribution,
                }
                for wc in self.weighted_candidates
            ],
            "ranking": list(self.ranking),
            "seal_hash": self.seal_hash,
            "mandate_applied": self.mandate_applied,
        }


class LatencyWeightedMandate:
    """Applies three-trigger weighting to steward election candidates."""

    def __init__(
        self,
        silence_flag: SilenceFlag,
        unwitnessed_flag: UnwitnessedCycleFlag,
        drag_flag: DeliberationDragFlag,
        candidates: tuple,
    ):
        if not isinstance(candidates, tuple) or len(candidates) == 0:
            raise LatencyWeightedMandateError("candidates must be a non-empty tuple")
        seen = set()
        for c in candidates:
            if not isinstance(c, LatencyStewardCandidate):
                raise LatencyWeightedMandateError(
                    "all candidates must be LatencyStewardCandidate"
                )
            if c.candidate_id in seen:
                raise LatencyWeightedMandateError(f"duplicate candidate: {c.candidate_id}")
            seen.add(c.candidate_id)
        self.silence_flag = silence_flag
        self.unwitnessed_flag = unwitnessed_flag
        self.drag_flag = drag_flag
        self.candidates = candidates
        self._mandate_applied = (
            silence_flag.active or unwitnessed_flag.active or drag_flag.active
        )

    def evaluate(self) -> LatencyWeightedMandateReading:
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
                drag_contrib = (
                    DELIBERATION_DRAG_WEIGHT * c.latency_tightness_score
                    if self.drag_flag.active
                    else 0.0
                )
                continuation_contrib = CONTINUATION_BASE * c.continuation_score
                adjusted = (
                    reengagement_contrib
                    + polling_contrib
                    + drag_contrib
                    + continuation_contrib
                )
            else:
                reengagement_contrib = 0.0
                polling_contrib = 0.0
                drag_contrib = 0.0
                continuation_contrib = c.continuation_score
                adjusted = c.continuation_score
            weighted.append(
                LatencyWeightedCandidate(
                    candidate_id=c.candidate_id,
                    base_score=c.continuation_score,
                    adjusted_score=adjusted,
                    reengagement_contribution=reengagement_contrib,
                    polling_contribution=polling_contrib,
                    continuation_contribution=continuation_contrib,
                    drag_contribution=drag_contrib,
                    latency_contribution=drag_contrib,
                )
            )
        ranking = tuple(
            wc.candidate_id
            for wc in sorted(
                weighted, key=lambda w: (-w.adjusted_score, w.candidate_id)
            )
        )
        payload = json.dumps(self._seal_payload(weighted), sort_keys=True)
        seal_hash = hashlib.sha256(payload.encode()).hexdigest()
        return LatencyWeightedMandateReading(
            chamber_silence_active=self.silence_flag.active,
            unwitnessed_cycles_active=self.unwitnessed_flag.active,
            deliberation_drag_active=self.drag_flag.active,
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
                    "drag_contribution": wc.drag_contribution,
                    "latency_contribution": wc.latency_contribution,
                }
                for wc in weighted
            ]
        }


class LatencyWeightedMandateVerifier:
    """Verifies a LatencyWeightedMandateReading seal."""

    @staticmethod
    def verify(reading: LatencyWeightedMandateReading) -> bool:
        recomputed = hashlib.sha256(
            json.dumps(
                LatencyWeightedMandate._seal_payload(list(reading.weighted_candidates)),
                sort_keys=True,
            ).encode()
        ).hexdigest()
        return recomputed == reading.seal_hash


class LatencyWeightedMandateMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the latency-weighted mandate."""

    @staticmethod
    def render(reading: LatencyWeightedMandateReading) -> str:
        lines = [
            "# Latency-Weighted Mandate Reading",
            "",
            f"- Chamber silence active: {reading.chamber_silence_active}",
            f"- Unwitnessed cycles active: {reading.unwitnessed_cycles_active}",
            f"- Deliberation drag active: {reading.deliberation_drag_active}",
            f"- Mandate applied: {reading.mandate_applied}",
            f"- Seal hash: {reading.seal_hash[:16]}...",
            "",
            "| Candidate | Base | Adjusted | Silence | Polling | Drag | Continuation |",
            "|---|---|---|---|---|---|---|",
        ]
        for wc in reading.weighted_candidates:
            lines.append(
                f"| {wc.candidate_id} | {wc.base_score:.2f} | "
                f"{wc.adjusted_score:.2f} | {wc.reengagement_contribution:.2f} | "
                f"{wc.polling_contribution:.2f} | {wc.drag_contribution:.2f} | "
                f"{wc.continuation_contribution:.2f} |"
            )
        lines.append("")
        lines.append(f"**Ranking:** {', '.join(reading.ranking)}")
        return "\n".join(lines)
