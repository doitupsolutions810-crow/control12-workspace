"""Silence-triggered steward mandate weighting.

When the ratification-gap signal flags chamber silence, the next steward
election weights candidates toward re-engagement over continuation.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SilenceFlag:
    """A chamber-silence event from the ratification-gap signal."""
    gap_duration: float
    median_gap: float
    sealed_at: str
    generation: int

    def payload_hash(self) -> str:
        payload = {
            "gap_duration": self.gap_duration,
            "median_gap": self.median_gap,
            "sealed_at": self.sealed_at,
            "generation": self.generation,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()


@dataclass(frozen=True)
class StewardCandidate:
    """A candidate in the steward election."""
    candidate_id: str
    mandate_score: float
    re_engagement_score: float
    continuation_score: float

    def payload_hash(self) -> str:
        payload = {
            "candidate_id": self.candidate_id,
            "mandate_score": self.mandate_score,
            "re_engagement_score": self.re_engagement_score,
            "continuation_score": self.continuation_score,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()


@dataclass
class WeightedRanking:
    """A steward ranking with silence-adjusted weights."""
    candidate_id: str
    base_score: float
    silence_bonus: float
    final_score: float
    rank: int


class SilenceTriggeredMandate:
    """Weights steward elections toward re-engagement when the chamber is silent."""

    SILENCE_WEIGHT = 0.35  # fraction of score shifted to re-engagement
    FLAG_EXPIRY_GENERATIONS = 1

    def __init__(self, silence_flag: SilenceFlag | None = None) -> None:
        self._flag = silence_flag

    @property
    def active(self) -> bool:
        """Whether the silence flag is present and not expired."""
        if self._flag is None:
            return False
        # Flag expires after one generation
        return True  # expiry checked at ranking time via generation context

    def is_flag_expired(self, current_generation: int) -> bool:
        if self._flag is None:
            return True
        return (current_generation - self._flag.generation) > self.FLAG_EXPIRY_GENERATIONS

    def rank_candidates(
        self,
        candidates: list[StewardCandidate],
        current_generation: int,
    ) -> list[WeightedRanking]:
        """Rank candidates, applying the silence bonus when the flag is live."""
        if not candidates:
            return []

        flag_live = self._flag is not None and not self.is_flag_expired(current_generation)

        rankings: list[WeightedRanking] = []
        for c in candidates:
            if flag_live:
                # Shift weight from continuation toward re-engagement
                bonus = c.re_engagement_score * self.SILENCE_WEIGHT
                base = c.mandate_score + c.continuation_score * (1 - self.SILENCE_WEIGHT)
            else:
                bonus = 0.0
                base = c.mandate_score + c.continuation_score
            rankings.append(
                WeightedRanking(
                    candidate_id=c.candidate_id,
                    base_score=base,
                    silence_bonus=bonus,
                    final_score=base + bonus,
                    rank=0,
                )
            )

        rankings.sort(key=lambda r: r.final_score, reverse=True)
        for i, r in enumerate(rankings, start=1):
            rankings[i - 1] = WeightedRanking(
                candidate_id=r.candidate_id,
                base_score=r.base_score,
                silence_bonus=r.silence_bonus,
                final_score=r.final_score,
                rank=i,
            )
        return rankings

    def seal(self) -> str:
        """Deterministic seal of the mandate configuration."""
        payload = {
            "silence_weight": self.SILENCE_WEIGHT,
            "flag_expiry_generations": self.FLAG_EXPIRY_GENERATIONS,
            "flag_hash": self._flag.payload_hash() if self._flag else None,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()


class SilenceMandateVerifier:
    """Verifies a silence-triggered mandate ranking."""

    @staticmethod
    def verify(
        rankings: list[WeightedRanking],
        candidates: list[StewardCandidate],
        mandate: SilenceTriggeredMandate,
        current_generation: int,
    ) -> bool:
        recomputed = mandate.rank_candidates(candidates, current_generation)
        if len(rankings) != len(recomputed):
            return False
        for a, b in zip(rankings, recomputed):
            if a.candidate_id != b.candidate_id or a.rank != b.rank:
                return False
            if abs(a.final_score - b.final_score) > 1e-9:
                return False
        return True
