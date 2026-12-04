"""Steward lineage trace — temperament history across steward terms.

Tracks each steward's stabilizer-versus-risk-taker score per term,
seals the lineage as an attested chain, and exposes queries for
pattern detection across the federation's steward history.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Sequence, Tuple


class Temperament(Enum):
    STABILIZER = "stabilizer"
    RISK_TAKER = "risk_taker"
    MIXED = "mixed"


@dataclass(frozen=True)
class StewardTermRecord:
    """One steward's temperament score for a single term."""
    steward_id: str
    term_number: int
    stabilizer_score: float
    risk_taker_score: float
    divergence_projection_read: float
    chamber_alignment: float
    mandate_score: float

    def temperament(self) -> Temperament:
        if self.stabilizer_score - self.risk_taker_score > 0.15:
            return Temperament.STABILIZER
        if self.risk_taker_score - self.stabilizer_score > 0.15:
            return Temperament.RISK_TAKER
        return Temperament.MIXED

    def payload_hash(self) -> str:
        payload = {
            "steward_id": self.steward_id,
            "term_number": self.term_number,
            "stabilizer_score": round(self.stabilizer_score, 6),
            "risk_taker_score": round(self.risk_taker_score, 6),
            "divergence_projection_read": round(self.divergence_projection_read, 6),
            "chamber_alignment": round(self.chamber_alignment, 6),
            "mandate_score": round(self.mandate_score, 6),
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class LineageSeal:
    """Attested chain linking consecutive steward term records."""
    steward_id: str
    records: Tuple[StewardTermRecord, ...]
    chain_hash: str

    @property
    def length(self) -> int:
        return len(self.records)


class StewardLineageTrace:
    """Records steward temperament history and seals it as a chain."""

    def __init__(self) -> None:
        self._records: List[StewardTermRecord] = []

    def record_term(self, term: StewardTermRecord) -> LineageSeal:
        self._records.append(term)
        return self._seal_chain(self._records_for(term.steward_id))

    def _records_for(self, steward_id: str) -> List[StewardTermRecord]:
        return [r for r in self._records if r.steward_id == steward_id]

    def _seal_chain(self, records: Sequence[StewardTermRecord]) -> LineageSeal:
        if not records:
            return LineageSeal(steward_id="", records=(), chain_hash="")
        parts = [r.payload_hash() for r in records]
        chain = hashlib.sha256("|".join(parts).encode()).hexdigest()
        return LineageSeal(
            steward_id=records[0].steward_id,
            records=tuple(records),
            chain_hash=chain,
        )

    def lineage(self, steward_id: str) -> LineageSeal:
        return self._seal_chain(self._records_for(steward_id))

    def dominant_temperament(self, steward_id: str) -> Optional[Temperament]:
        records = self._records_for(steward_id)
        if not records:
            return None
        counts = {t: 0 for t in Temperament}
        for r in records:
            counts[r.temperament()] += 1
        return max(counts, key=counts.get)  # type: ignore

    def temperament_trend(self, steward_id: str) -> Optional[str]:
        """Returns 'stabilizing', 'destabilizing', or 'stable' across terms."""
        records = self._records_for(steward_id)
        if len(records) < 2:
            return None
        deltas = []
        for i in range(1, len(records)):
            prev, cur = records[i - 1], records[i]
            prev_gap = prev.stabilizer_score - prev.risk_taker_score
            cur_gap = cur.stabilizer_score - cur.risk_taker_score
            deltas.append(cur_gap - prev_gap)
        avg = sum(deltas) / len(deltas)
        if avg > 0.05:
            return "stabilizing"
        if avg < -0.05:
            return "destabilizing"
        return "stable"

    def federation_lineages(self) -> Dict[str, LineageSeal]:
        ids = {r.steward_id for r in self._records}
        return {sid: self.lineage(sid) for sid in sorted(ids)}


class LineageTraceVerifier:
    """Recomputes lineage seals to detect tampering."""

    @staticmethod
    def verify(seal: LineageSeal) -> bool:
        if not seal.records:
            return seal.chain_hash == ""
        parts = [r.payload_hash() for r in seal.records]
        expected = hashlib.sha256("|".join(parts).encode()).hexdigest()
        return expected == seal.chain_hash

    @staticmethod
    def verify_record(record: StewardTermRecord, expected_hash: str) -> bool:
        return record.payload_hash() == expected_hash
