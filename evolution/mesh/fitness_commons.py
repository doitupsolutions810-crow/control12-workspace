"""Fitness commons: a shared, attested pool of survival rankings any mesh can query."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from cross_mesh_fitness_exchange import (
    CrossMeshFitnessExchange,
    ForeignFitnessRanking,
    WeightedFitnessEvidence,
)


@dataclass
class CommonsEntry:
    """One module's pooled fitness record across meshes."""
    module_name: str
    native_scores: Dict[str, float]  # mesh_id -> score
    foreign_scores: Dict[str, float]  # mesh_id -> score
    contributor_count: int
    pooled_score: float
    last_updated: float = field(default_factory=time.time)

    def consensus_strength(self) -> float:
        """How much agreement exists across contributors."""
        if len(self.native_scores) + len(self.foreign_scores) < 2:
            return 0.0
        scores = list(self.native_scores.values()) + list(self.foreign_scores.values())
        mean = sum(scores) / len(scores)
        variance = sum((s - mean) ** 2 for s in scores) / len(scores)
        # Low variance = high consensus. Map to 0-1.
        return max(0.0, 1.0 - variance * 4)


class FitnessCommons:
    """Aggregates fitness evidence from many meshes into one queryable pool."""

    def __init__(self):
        self.entries: Dict[str, CommonsEntry] = {}
        self.contributor_meshes: Set[str] = set()

    def ingest_exchange(self, source_mesh_id: str, exchange: CrossMeshFitnessExchange) -> None:
        """Fold one mesh's blended rankings into the commons."""
        self.contributor_meshes.add(source_mesh_id)
        for evidence in exchange.rank_modules():
            name = evidence.module_name
            if name not in self.entries:
                self.entries[name] = CommonsEntry(
                    module_name=name,
                    native_scores={},
                    foreign_scores={},
                    contributor_count=0,
                    pooled_score=0.0,
                )
            entry = self.entries[name]
            if evidence.native_score is not None:
                entry.native_scores[source_mesh_id] = evidence.native_score
            if evidence.foreign_weight > 0:
                entry.foreign_scores[source_mesh_id] = evidence.foreign_score
            entry.contributor_count = len(entry.native_scores) + len(entry.foreign_scores)
            entry.last_updated = time.time()
            self._recompute(entry)

    def _recompute(self, entry: CommonsEntry) -> None:
        all_scores = list(entry.native_scores.values()) + list(entry.foreign_scores.values())
        if not all_scores:
            entry.pooled_score = 0.0
            return
        # Weight by contributor count: more agreement, more trust in the pool.
        entry.pooled_score = round(sum(all_scores) / len(all_scores), 6)

    def query(self, module_name: str) -> Optional[CommonsEntry]:
        return self.entries.get(module_name)

    def top_modules(self, limit: int = 10) -> List[CommonsEntry]:
        ranked = sorted(self.entries.values(), key=lambda e: e.pooled_score, reverse=True)
        return ranked[:limit]

    def contested_modules(self, threshold: float = 0.4) -> List[CommonsEntry]:
        """Modules where contributors disagree sharply."""
        return [e for e in self.entries.values() if e.consensus_strength() < threshold and e.contributor_count >= 2]

    def seal(self) -> str:
        payload = {
            "contributors": sorted(self.contributor_meshes),
            "modules": {
                name: {
                    "pooled": e.pooled_score,
                    "contributors": e.contributor_count,
                    "consensus": round(e.consensus_strength(), 6),
                }
                for name, e in sorted(self.entries.items())
            },
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class CommonsVerifier:
    """Recomputes a commons seal to verify integrity."""

    @staticmethod
    def verify(commons: FitnessCommons, claimed_seal: str) -> bool:
        return commons.seal() == claimed_seal
