"""Lineage-weighted fitness import across federation bridges.

When a mesh imports another mesh's fitness rankings, the weight of each
imported ranking is scaled by the stability of the steward lineage that
produced it. A ranking from a long stabilizer dynasty counts more than one
from a volatile risk-taker line.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple


# —— data carriers ——


@dataclass(frozen=True)
class ImportedRanking:
    """A foreign fitness ranking offered for import."""
    source_mesh: str
    module: str
    score: float
    bridge_age_days: int
    steward_lineage_id: str
    lineage_stability: float  # 0.0 (volatile) .. 1.0 (stable dynasty)


@dataclass(frozen=True)
class WeightedImport:
    """An imported ranking after lineage-stability weighting."""
    source_mesh: str
    module: str
    raw_score: float
    weighted_score: float
    weight_applied: float
    lineage_id: str


@dataclass(frozen=True)
class LineageWeightedImportSeal:
    """Attested record of a lineage-weighted import batch."""
    payload_hash: str
    entry_count: int
    source_meshes: Tuple[str, ...]
    average_weight: float


# —— core logic ——


class LineageWeightedImporter:
    """Weights foreign fitness rankings by producing steward-lineage stability."""

    # Bridge-age decay: full weight at 0 days, 1/8 at 90 days (mirrors cross-mesh exchange).
    BRIDGE_HALF_LIFE_DAYS = 30.0
    # Lineage stability blends with bridge age; stability dominates.
    STABILITY_WEIGHT = 0.7
    BRIDGE_WEIGHT = 0.3

    def __init__(self, rankings: Sequence[ImportedRanking]) -> None:
        self._rankings = list(rankings)

    def _bridge_factor(self, age_days: int) -> float:
        return 0.5 ** (age_days / self.BRIDGE_HALF_LIFE_DAYS)

    def _composite_weight(self, ranking: ImportedRanking) -> float:
        bridge = self._bridge_factor(ranking.bridge_age_days)
        return self.STABILITY_WEIGHT * ranking.lineage_stability + self.BRIDGE_WEIGHT * bridge

    def import_rankings(self) -> List[WeightedImport]:
        results: List[WeightedImport] = []
        for r in self._rankings:
            w = self._composite_weight(r)
            results.append(
                WeightedImport(
                    source_mesh=r.source_mesh,
                    module=r.module,
                    raw_score=r.score,
                    weighted_score=r.score * w,
                    weight_applied=w,
                    lineage_id=r.steward_lineage_id,
                )
            )
        results.sort(key=lambda x: x.weighted_score, reverse=True)
        return results

    def seal(self) -> LineageWeightedImportSeal:
        imports = self.import_rankings()
        payload = json.dumps(
            [{
                "source_mesh": i.source_mesh,
                "module": i.module,
                "raw_score": i.raw_score,
                "weighted_score": i.weighted_score,
                "weight_applied": i.weight_applied,
                "lineage_id": i.lineage_id,
            } for i in imports],
            sort_keys=True,
        )
        payload_hash = hashlib.sha256(payload.encode()).hexdigest()
        meshes = tuple(sorted({i.source_mesh for i in imports}))
        avg_weight = sum(i.weight_applied for i in imports) / len(imports) if imports else 0.0
        return LineageWeightedImportSeal(
            payload_hash=payload_hash,
            entry_count=len(imports),
            source_meshes=meshes,
            average_weight=avg_weight,
        )


# —— verification ——


class LineageWeightedImportVerifier:
    """Recomputes seals to detect tampering."""

    @staticmethod
    def verify(seal: LineageWeightedImportSeal, importer: LineageWeightedImporter) -> bool:
        return importer.seal().payload_hash == seal.payload_hash
