import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class ReadinessRecord:
    genome_tag: str
    readiness_score: float
    witness_freshness: float
    climate_score: float
    sealed_at: float
    payload_hash: str = ""
    divergence_score: float = 0.0  # 0 = identical constitutional band to parent

    def __post_init__(self):
        if not self.payload_hash:
            self.payload_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        payload = {
            "genome_tag": self.genome_tag,
            "readiness_score": round(self.readiness_score, 6),
            "witness_freshness": round(self.witness_freshness, 6),
            "climate_score": round(self.climate_score, 6),
            "sealed_at": self.sealed_at,
            "divergence_score": round(self.divergence_score, 6),
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def verify(self) -> bool:
        return self.payload_hash == self._compute_hash()


@dataclass
class AncestorRanking:
    records: List[ReadinessRecord] = field(default_factory=list)
    bonus_threshold: float = 0.85
    decay_half_life_hours: float = 168.0  # 7 days
    divergence_penalty_weight: float = 0.5  # max penalty fraction

    def add_record(self, record: ReadinessRecord) -> None:
        if not record.verify():
            raise ValueError(f"record for {record.genome_tag} failed hash verification")
        self.records = [r for r in self.records if r.genome_tag != record.genome_tag]
        self.records.append(record)

    def _time_decay(self, sealed_at: float, now: float) -> float:
        age_hours = max(0.0, (now - sealed_at) / 3600.0)
        return 0.5 ** (age_hours / self.decay_half_life_hours)

    def _divergence_penalty(self, divergence_score: float) -> float:
        # Penalty scales linearly: 0 divergence = no penalty, 1.0 = full weight
        return 1.0 - (divergence_score * self.divergence_penalty_weight)

    def rank(self, now: Optional[float] = None) -> List[Tuple[str, float]]:
        now = now if now is not None else time.time()
        scored: List[Tuple[str, float]] = []
        for rec in self.records:
            decay = self._time_decay(rec.sealed_at, now)
            base = rec.readiness_score * decay
            bonus = 0.1 if rec.readiness_score >= self.bonus_threshold else 0.0
            penalty = self._divergence_penalty(rec.divergence_score)
            scored.append((rec.genome_tag, round((base + bonus) * penalty, 6)))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored

    def preferred_ancestor(self, now: Optional[float] = None) -> Optional[str]:
        ranked = self.rank(now)
        return ranked[0][0] if ranked else None

    def seal_ranking(self, now: Optional[float] = None) -> str:
        ranked = self.rank(now)
        payload = {"ranked": ranked, "sealed_at": now if now is not None else time.time()}
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()
