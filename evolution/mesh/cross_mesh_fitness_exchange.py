"""Cross-mesh fitness exchange: import foreign fitness rankings as soft evidence,
weighted by bridge ratification age."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


FULL_PRIORITY = 0.8
PROVISIONAL_FLOOR = 0.3


@dataclass
class ForeignFitnessRanking:
    """A fitness ranking imported from a peer mesh."""
    source_mesh_id: str
    bridge_id: str
    rankings: Dict[str, float]  # module_name -> fitness score
    ratification_age_days: float
    imported_at: float = field(default_factory=time.time)

    def weight(self) -> float:
        """Bridge ratification age decays influence: 1.0 at day 0, halves every 30 days."""
        return 0.5 ** (self.ratification_age_days / 30.0)


@dataclass
class WeightedFitnessEvidence:
    module_name: str
    native_score: Optional[float]
    foreign_score: float
    foreign_weight: float
    blended_score: float
    sources: List[str]


class CrossMeshFitnessExchange:
    """Merges native fitness scores with foreign rankings, weighted by bridge age."""

    def __init__(self, native_ledger: Dict[str, float]):
        self.native_ledger = dict(native_ledger)
        self.foreign_rankings: List[ForeignFitnessRanking] = []

    def import_ranking(self, ranking: ForeignFitnessRanking) -> None:
        self.foreign_rankings.append(ranking)

    def blended_score(self, module_name: str) -> WeightedFitnessEvidence:
        native = self.native_ledger.get(module_name)
        foreign_total = 0.0
        weight_total = 0.0
        sources: List[str] = []
        for fr in self.foreign_rankings:
            if module_name in fr.rankings:
                w = fr.weight()
                foreign_total += fr.rankings[module_name] * w
                weight_total += w
                sources.append(fr.source_mesh_id)
        if weight_total > 0:
            foreign_avg = foreign_total / weight_total
        else:
            foreign_avg = 0.0
        if native is not None and weight_total > 0:
            blended = 0.6 * native + 0.4 * foreign_avg
        elif native is not None:
            blended = native
        elif weight_total > 0:
            blended = foreign_avg
        else:
            blended = 0.0
        return WeightedFitnessEvidence(
            module_name=module_name,
            native_score=native,
            foreign_score=foreign_avg,
            foreign_weight=weight_total,
            blended_score=round(blended, 6),
            sources=sources,
        )

    def rank_modules(self) -> List[WeightedFitnessEvidence]:
        modules = set(self.native_ledger.keys())
        for fr in self.foreign_rankings:
            modules |= set(fr.rankings.keys())
        results = [self.blended_score(m) for m in modules]
        results.sort(key=lambda e: e.blended_score, reverse=True)
        return results

    def seal(self) -> str:
        payload = {
            "native_count": len(self.native_ledger),
            "foreign_sources": [fr.source_mesh_id for fr in self.foreign_rankings],
            "rankings": {e.module_name: e.blended_score for e in self.rank_modules()},
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class FitnessExchangeVerifier:
    """Recomputes a sealed exchange to verify integrity."""

    @staticmethod
    def verify(exchange: CrossMeshFitnessExchange, claimed_seal: str) -> bool:
        return exchange.seal() == claimed_seal
