import hashlib
import json
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PromotionPrecedent:
    node_id: str
    probation_score: float
    fitness_contribution: float
    witness_compliance: float
    climate_alignment: float
    outcome: str  # "promoted" | "rejected" | "extended"
    seal_hash: str
    term_days: int

    def payload_hash(self) -> str:
        payload = {
            "node_id": self.node_id,
            "probation_score": round(self.probation_score, 6),
            "fitness_contribution": round(self.fitness_contribution, 6),
            "witness_compliance": round(self.witness_compliance, 6),
            "climate_alignment": round(self.climate_alignment, 6),
            "outcome": self.outcome,
            "seal_hash": self.seal_hash,
            "term_days": self.term_days,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


@dataclass
class PrecedentQuery:
    min_probation_score: Optional[float] = None
    outcome: Optional[str] = None
    min_fitness: Optional[float] = None


class PromotionPrecedentIndex:
    def __init__(self):
        self._records: list[PromotionPrecedent] = []

    def add(self, precedent: PromotionPrecedent) -> str:
        computed = precedent.payload_hash()
        if computed != precedent.seal_hash:
            raise ValueError(f"seal hash mismatch for node {precedent.node_id}")
        self._records.append(precedent)
        return computed

    def query(self, q: PrecedentQuery) -> list[PromotionPrecedent]:
        results = self._records
        if q.min_probation_score is not None:
            results = [r for r in results if r.probation_score >= q.min_probation_score]
        if q.outcome is not None:
            results = [r for r in results if r.outcome == q.outcome]
        if q.min_fitness is not None:
            results = [r for r in results if r.fitness_contribution >= q.min_fitness]
        return sorted(results, key=lambda r: r.probation_score, reverse=True)

    def pattern_summary(self) -> dict:
        if not self._records:
            return {"count": 0, "promoted": 0, "rejected": 0, "extended": 0,
                    "avg_probation_score": 0.0, "avg_fitness_promoted": 0.0}
        promoted = [r for r in self._records if r.outcome == "promoted"]
        rejected = [r for r in self._records if r.outcome == "rejected"]
        extended = [r for r in self._records if r.outcome == "extended"]
        avg_fitness_promoted = (
            sum(r.fitness_contribution for r in promoted) / len(promoted) if promoted else 0.0
        )
        return {
            "count": len(self._records),
            "promoted": len(promoted),
            "rejected": len(rejected),
            "extended": len(extended),
            "avg_probation_score": round(
                sum(r.probation_score for r in self._records) / len(self._records), 6
            ),
            "avg_fitness_promoted": round(avg_fitness_promoted, 6),
        }

    def seal(self) -> str:
        payload = {
            "count": len(self._records),
            "records": [r.payload_hash() for r in sorted(self._records, key=lambda x: x.node_id)],
            "summary": self.pattern_summary(),
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class PrecedentIndexVerifier:
    @staticmethod
    def verify(index: PromotionPrecedentIndex, claimed_seal: str) -> bool:
        return index.seal() == claimed_seal

    @staticmethod
    def verify_record(precedent: PromotionPrecedent) -> bool:
        return precedent.payload_hash() == precedent.seal_hash
