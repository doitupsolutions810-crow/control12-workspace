"""UnifiedDeliberationIndex — sealed index binding promotion precedents, crisis markers, threshold amendments, and steward lineages into one queryable corpus."""
import hashlib
import json
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any


@dataclass
class DeliberationEntry:
    entry_type: str
    entry_id: str
    payload_hash: str
    timestamp: str
    seal: str = ""

    def compute_seal(self) -> str:
        payload = f"{self.entry_type}|{self.entry_id}|{self.payload_hash}|{self.timestamp}"
        return hashlib.sha256(payload.encode()).hexdigest()

    def seal_entry(self) -> None:
        self.seal = self.compute_seal()

    def verify(self) -> bool:
        return self.seal == self.compute_seal()


@dataclass
class UnifiedDeliberationIndex:
    entries: List[DeliberationEntry] = field(default_factory=list)
    index_seal: str = ""

    def add_entry(self, entry: DeliberationEntry) -> None:
        entry.seal_entry()
        self.entries.append(entry)
        self._recompute_index_seal()

    def _recompute_index_seal(self) -> None:
        chain = "|".join(e.seal for e in self.entries)
        self.index_seal = hashlib.sha256(chain.encode()).hexdigest()

    def query_by_type(self, entry_type: str) -> List[DeliberationEntry]:
        return [e for e in self.entries if e.entry_type == entry_type]

    def query_by_id(self, entry_id: str) -> Optional[DeliberationEntry]:
        for e in self.entries:
            if e.entry_id == entry_id:
                return e
        return None

    def verify_index(self) -> bool:
        if not all(e.verify() for e in self.entries):
            return False
        chain = "|".join(e.seal for e in self.entries)
        return self.index_seal == hashlib.sha256(chain.encode()).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entries": [
                {"entry_type": e.entry_type, "entry_id": e.entry_id,
                 "payload_hash": e.payload_hash, "timestamp": e.timestamp, "seal": e.seal}
                for e in self.entries
            ],
            "index_seal": self.index_seal,
        }

    @staticmethod
    def from_dict(data: Dict[str, Any]) -> "UnifiedDeliberationIndex":
        idx = UnifiedDeliberationIndex()
        for raw in data.get("entries", []):
            e = DeliberationEntry(
                entry_type=raw["entry_type"], entry_id=raw["entry_id"],
                payload_hash=raw["payload_hash"], timestamp=raw["timestamp"], seal=raw["seal"]
            )
            idx.entries.append(e)
        idx.index_seal = data.get("index_seal", "")
        return idx
