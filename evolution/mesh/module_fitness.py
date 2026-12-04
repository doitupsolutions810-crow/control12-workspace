"""Module fitness function — the genome's evolutionary pressure formalized.

A module earns fitness by being easy to prove: fresh witnesses, calm climate
at graduation, clean synthetic suites, and low re-litigation cost. Modules
that repeatedly fail their own proof starve; modules that stay verifiable
compound trust across generations.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional


FITNESS_WEIGHTS = {
    "witness_freshness": 0.35,   # most recent compliant witness age
    "graduation_calm": 0.25,     # climate score at last graduation
    "suite_cleanliness": 0.20,   # synthetic suite pass rate
    "relitigation_cost": 0.20,   # inverse of re-litigation frequency
}

STALE_WITNESS_DAYS = 90


@dataclass
class FitnessSignal:
    """One observable input to the fitness score."""
    witness_age_days: float = 0.0
    climate_score: float = 1.0
    suite_pass_rate: float = 1.0
    relitigation_count: int = 0
    measurement_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def witness_freshness(self) -> float:
        """1.0 for a brand-new witness, decaying to 0 over STALE_WITNESS_DAYS."""
        if self.witness_age_days >= STALE_WITNESS_DAYS:
            return 0.0
        return max(0.0, 1.0 - self.witness_age_days / STALE_WITNESS_DAYS)

    def relitigation_inverse(self) -> float:
        """More re-litigations means lower fitness. Saturates at 5."""
        return max(0.0, 1.0 - self.relitigation_count / 5.0)


@dataclass
class ModuleFitness:
    """Sealed fitness record for one module."""
    module_name: str
    score: float
    breakdown: dict
    sealed_at: str
    payload_hash: str

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True)


class FitnessFunction:
    """Computes and seals per-module fitness scores.

    The score is a weighted blend of four signals. It is deterministic:
    the same signals always produce the same hash, so any auditor can
    recompute it from the raw measurements.
    """

    def __init__(self, weights: Optional[dict] = None):
        self.weights = weights or dict(FITNESS_WEIGHTS)

    def compute(self, module_name: str, signal: FitnessSignal) -> ModuleFitness:
        breakdown = {
            "witness_freshness": round(signal.witness_freshness(), 4),
            "graduation_calm": round(signal.climate_score, 4),
            "suite_cleanliness": round(signal.suite_pass_rate, 4),
            "relitigation_cost": round(signal.relitigation_inverse(), 4),
        }
        score = sum(breakdown[k] * self.weights[k] for k in breakdown)
        score = round(score, 4)

        payload = {
            "module": module_name,
            "score": score,
            "breakdown": breakdown,
            "sealed_at": signal.measurement_at,
        }
        payload_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()

        return ModuleFitness(
            module_name=module_name,
            score=score,
            breakdown=breakdown,
            sealed_at=signal.measurement_at,
            payload_hash=payload_hash,
        )


class FitnessLedger:
    """Stores sealed fitness records and ranks modules by survival fitness."""

    def __init__(self):
        self._records: dict[str, ModuleFitness] = {}

    def record(self, fitness: ModuleFitness) -> None:
        self._records[fitness.module_name] = fitness

    def get(self, module_name: str) -> Optional[ModuleFitness]:
        return self._records.get(module_name)

    def ranking(self) -> list[ModuleFitness]:
        """Modules ordered from fittest to least fit."""
        return sorted(self._records.values(), key=lambda f: f.score, reverse=True)

    def starving(self, threshold: float = 0.3) -> list[str]:
        """Modules below the survival threshold — candidates for retirement."""
        return [f.module_name for f in self._records.values() if f.score < threshold]
