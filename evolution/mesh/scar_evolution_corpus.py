import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class Classification(Enum):
    FATAL = "fatal"
    CONTEXTUAL = "contextual"
    ESCALATED = "escalated"


@dataclass
class ScarEvolutionEntry:
    scar_id: str
    root_cause_hash: str
    old_classification: Classification
    new_classification: Classification
    reclassification_seal: str
    timestamp: str
    proposing_mesh: str
    cross_sign_count: int

    def payload_hash(self) -> str:
        payload = {
            "scar_id": self.scar_id,
            "root_cause_hash": self.root_cause_hash,
            "old": self.old_classification.value,
            "new": self.new_classification.value,
            "seal": self.reclassification_seal,
            "timestamp": self.timestamp,
            "mesh": self.proposing_mesh,
            "cross_signs": self.cross_sign_count,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


@dataclass
class DirectionalDrift:
    scar_id: str
    direction: str
    severity_delta: float
    confidence: float
    entry_count: int

    def seal(self) -> str:
        payload = {
            "scar_id": self.scar_id,
            "direction": self.direction,
            "severity_delta": round(self.severity_delta, 4),
            "confidence": round(self.confidence, 4),
            "entry_count": self.entry_count,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class ScarEvolutionCorpus:
    def __init__(self):
        self._entries: Dict[str, List[ScarEvolutionEntry]] = field(default_factory=dict)
        self._seal_cache: Optional[str] = None

    def record(self, entry: ScarEvolutionEntry) -> None:
        self._entries.setdefault(entry.scar_id, []).append(entry)
        self._seal_cache = None

    def entries_for(self, scar_id: str) -> List[ScarEvolutionEntry]:
        return list(self._entries.get(scar_id, []))

    def all_scars(self) -> List[str]:
        return sorted(self._entries.keys())

    def seal(self) -> str:
        if self._seal_cache:
            return self._seal_cache
        parts = []
        for scar_id in self.all_scars():
            for entry in self._entries[scar_id]:
                parts.append(entry.payload_hash())
        self._seal_cache = hashlib.sha256("|".join(parts).encode()).hexdigest()
        return self._seal_cache


class DirectionalDriftQuery:
    SEVERITY = {
        Classification.FATAL: 1.0,
        Classification.CONTEXTUAL: 0.5,
        Classification.ESCALATED: 1.0,
    }

    def __init__(self, corpus: ScarEvolutionCorpus):
        self.corpus = corpus

    def query(self, scar_id: str) -> Optional[DirectionalDrift]:
        entries = self.corpus.entries_for(scar_id)
        if len(entries) < 2:
            return None
        ordered = sorted(entries, key=lambda e: e.timestamp)
        first, last = ordered[0], ordered[-1]
        delta = self.SEVERITY[last.new_classification] - self.SEVERITY[first.old_classification]
        if abs(delta) < 1e-9:
            direction = "stable"
        elif delta < 0:
            direction = "softening"
        else:
            direction = "hardening"
        confidence = min(1.0, len(ordered) / 5.0)
        return DirectionalDrift(
            scar_id=scar_id,
            direction=direction,
            severity_delta=delta,
            confidence=confidence,
            entry_count=len(ordered),
        )

    def fleet_drift(self) -> List[DirectionalDrift]:
        results = []
        for scar_id in self.corpus.all_scars():
            drift = self.query(scar_id)
            if drift and drift.direction != "stable":
                results.append(drift)
        return sorted(results, key=lambda d: abs(d.severity_delta), reverse=True)

    def seal(self) -> str:
        parts = [d.seal() for d in self.fleet_drift()]
        return hashlib.sha256("|".join(parts).encode()).hexdigest()
