from __future__ import annotations
import hashlib, json
from typing import List, Dict

def entry_hash(entry: Dict) -> str:
    canonical = json.dumps(entry, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()

class RollingHistory:
    def __init__(self, cap: int = 100):
        self.cap = cap
        self.entries: List[Dict] = []

    def append(self, entry: Dict) -> None:
        entry = dict(entry)
        entry["entry_hash"] = entry_hash(entry)
        self.entries.append(entry)
        if len(self.entries) > self.cap:
            self.entries = self.entries[-self.cap:]

def sparkline(entries: List[Dict]) -> str:
    if not entries:
        return "no history"
    parts = []
    for e in entries:
        parts.append(f'{e.get("gate","?")}:{e.get("status","?")}')
    return " | ".join(parts)
