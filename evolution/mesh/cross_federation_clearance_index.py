"""Cross-federation clearance index.

Aggregates sealed clearance appendix records from allied meshes into a
queryable constitutional risk index. Any mesh can ask which existential
thresholds passed with active breaches in the room, turning the clearance
record into standing constitutional memory the preamble reads before
drafting new crisis classes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Sequence, Set, Tuple


class CrisisClass(Enum):
    EXISTENTIAL = "existential"
    SYSTEMIC = "systemic"
    ROUTINE = "routine"
    ADVISORY = "advisory"


class ClearanceStatus(Enum):
    BLOCKED = "blocked"
    NEAR_MISS = "near_miss"
    SAFE = "safe"


@dataclass(frozen=True)
class FederationClearanceRecord:
    """One clearance appendix record imported from an allied mesh."""
    federation_id: str
    vote_id: str
    crisis_class: CrisisClass
    status: ClearanceStatus
    breach_count: int
    near_miss_count: int
    composite_weight: float
    clearance_hash: str
    sealed_at: str

    def __post_init__(self) -> None:
        if not self.federation_id:
            raise ValueError("federation_id must be non-empty")
        if not self.vote_id:
            raise ValueError("vote_id must be non-empty")
        if self.breach_count < 0:
            raise ValueError("breach_count must be non-negative")
        if self.near_miss_count < 0:
            raise ValueError("near_miss_count must be non-negative")
        if self.composite_weight < 0.0:
            raise ValueError("composite_weight must be non-negative")
        if not self.clearance_hash:
            raise ValueError("clearance_hash must be non-empty")
        if not self.sealed_at:
            raise ValueError("sealed_at must be non-empty")

    def to_dict(self) -> dict:
        return {
            "federation_id": self.federation_id,
            "vote_id": self.vote_id,
            "crisis_class": self.crisis_class.value,
            "status": self.status.value,
            "breach_count": self.breach_count,
            "near_miss_count": self.near_miss_count,
            "composite_weight": self.composite_weight,
            "clearance_hash": self.clearance_hash,
            "sealed_at": self.sealed_at,
        }

    @property
    def record_hash(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode()).hexdigest()


@dataclass(frozen=True)
class ClassRiskSummary:
    """Aggregated risk for one crisis class across the federation."""
    crisis_class: CrisisClass
    total_records: int
    blocked_count: int
    near_miss_count: int
    safe_count: int
    total_breach_count: int
    total_near_miss_count: int
    max_composite_weight: float
    federations_represented: int

    @property
    def breach_rate(self) -> float:
        if self.total_records == 0:
            return 0.0
        return self.blocked_count / self.total_records

    @property
    def risk_score(self) -> float:
        """Higher means more constitutional risk in this class."""
        if self.total_records == 0:
            return 0.0
        base = self.breach_rate * 1.0
        near_miss_pressure = (self.near_miss_count / self.total_records) * 0.3
        weight_pressure = min(self.max_composite_weight, 1.0) * 0.2
        return base + near_miss_pressure + weight_pressure

    def to_dict(self) -> dict:
        return {
            "crisis_class": self.crisis_class.value,
            "total_records": self.total_records,
            "blocked_count": self.blocked_count,
            "near_miss_count": self.near_miss_count,
            "safe_count": self.safe_count,
            "total_breach_count": self.total_breach_count,
            "total_near_miss_count": self.total_near_miss_count,
            "max_composite_weight": self.max_composite_weight,
            "federations_represented": self.federations_represented,
            "breach_rate": self.breach_rate,
            "risk_score": self.risk_score,
        }


@dataclass(frozen=True)
class ClearanceIndexReading:
    """Sealed snapshot of the cross-federation clearance index."""
    summaries: Tuple[ClassRiskSummary, ...]
    total_records: int
    total_federations: int
    highest_risk_class: Optional[CrisisClass]
    index_hash: str

    def to_dict(self) -> dict:
        return {
            "summaries": [s.to_dict() for s in self.summaries],
            "total_records": self.total_records,
            "total_federations": self.total_federations,
            "highest_risk_class": (
                self.highest_risk_class.value if self.highest_risk_class else None
            ),
            "index_hash": self.index_hash,
        }


class ClearanceIndexError(Exception):
    pass


class CrossFederationClearanceIndex:
    """Aggregates clearance appendix records from allied meshes."""

    def __init__(self, records: Sequence[FederationClearanceRecord] = ()):
        self._records: List[FederationClearanceRecord] = list(records)
        self._by_class: Dict[CrisisClass, List[FederationClearanceRecord]] = {
            c: [] for c in CrisisClass
        }
        for rec in self._records:
            self._by_class[rec.crisis_class].append(rec)

    def add_record(self, record: FederationClearanceRecord) -> None:
        """Ingest one clearance record from an allied mesh."""
        if any(
            r.federation_id == record.federation_id and r.vote_id == record.vote_id
            for r in self._records
        ):
            raise ClearanceIndexError(
                f"duplicate record for federation {record.federation_id} "
                f"vote {record.vote_id}"
            )
        self._records.append(record)
        self._by_class[record.crisis_class].append(record)

    def _summarize_class(self, crisis_class: CrisisClass) -> ClassRiskSummary:
        recs = self._by_class[crisis_class]
        if not recs:
            return ClassRiskSummary(
                crisis_class=crisis_class,
                total_records=0,
                blocked_count=0,
                near_miss_count=0,
                safe_count=0,
                total_breach_count=0,
                total_near_miss_count=0,
                max_composite_weight=0.0,
                federations_represented=0,
            )
        blocked = sum(1 for r in recs if r.status == ClearanceStatus.BLOCKED)
        near_miss = sum(1 for r in recs if r.status == ClearanceStatus.NEAR_MISS)
        safe = sum(1 for r in recs if r.status == ClearanceStatus.SAFE)
        return ClassRiskSummary(
            crisis_class=crisis_class,
            total_records=len(recs),
            blocked_count=blocked,
            near_miss_count=near_miss,
            safe_count=safe,
            total_breach_count=sum(r.breach_count for r in recs),
            total_near_miss_count=sum(r.near_miss_count for r in recs),
            max_composite_weight=max(r.composite_weight for r in recs),
            federations_represented=len({r.federation_id for r in recs}),
        )

    def build_reading(self) -> ClearanceIndexReading:
        summaries = tuple(
            self._summarize_class(c) for c in CrisisClass if self._by_class[c]
        )
        # Include empty classes only if no records exist at all
        if not summaries:
            summaries = tuple(self._summarize_class(c) for c in CrisisClass)

        federations = {r.federation_id for r in self._records}
        highest: Optional[CrisisClass] = None
        highest_score = -1.0
        for s in summaries:
            if s.risk_score > highest_score:
                highest_score = s.risk_score
                highest = s.crisis_class

        payload = json.dumps(
            {
                "summaries": [s.to_dict() for s in summaries],
                "total_records": len(self._records),
                "total_federations": len(federations),
                "highest_risk_class": highest.value if highest else None,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        index_hash = hashlib.sha256(payload.encode()).hexdigest()
        return ClearanceIndexReading(
            summaries=summaries,
            total_records=len(self._records),
            total_federations=len(federations),
            highest_risk_class=highest,
            index_hash=index_hash,
        )

    def query_existential_breaches(self) -> List[FederationClearanceRecord]:
        """Return all existential-class records with active breaches."""
        return [
            r
            for r in self._by_class[CrisisClass.EXISTENTIAL]
            if r.status == ClearanceStatus.BLOCKED and r.breach_count > 0
        ]

    def federations_with_existential_breaches(self) -> Set[str]:
        return {r.federation_id for r in self.query_existential_breaches()}


class ClearanceIndexVerifier:
    """Verifies a clearance index reading against its source records."""

    @staticmethod
    def verify(
        reading: ClearanceIndexReading, index: CrossFederationClearanceIndex
    ) -> bool:
        try:
            recomputed = index.build_reading()
        except Exception:
            return False
        return recomputed.index_hash == reading.index_hash


class ClearanceIndexMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the audit page."""

    @staticmethod
    def render(reading: ClearanceIndexReading) -> str:
        lines = [
            "# Cross-Federation Clearance Index",
            "",
            f"**Total records:** {reading.total_records}",
            f"**Federations represented:** {reading.total_federations}",
            f"**Highest-risk class:** "
            f"{reading.highest_risk_class.value if reading.highest_risk_class else 'none'}",
            f"**Index hash:** `{reading.index_hash[:16]}...`",
            "",
            "| Crisis Class | Records | Blocked | Near-Miss | Safe | "
            "Breach Rate | Risk Score | Federations |",
            "|---|---|---|---|---|---|---|---|",
        ]
        for s in reading.summaries:
            lines.append(
                f"| {s.crisis_class.value} | {s.total_records} | "
                f"{s.blocked_count} | {s.near_miss_count} | {s.safe_count} | "
                f"{s.breach_rate:.2f} | {s.risk_score:.3f} | "
                f"{s.federations_represented} |"
            )
        lines.append("")
        lines.append("<sub>No JavaScript required. All values recomputable from sealed records.</sub>")
        return "\n".join(lines)
