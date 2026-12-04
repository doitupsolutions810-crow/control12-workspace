"""Anchor-hash query interface for the preamble integrity anchor.

Resolves an anchor hash against a local cache of AnchorRecord objects,
returning the bound dossier-chain tip, preamble chapter hash, and
verification status. Batch variant accepts multiple hashes.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional


class AnchorNotFound(Exception):
    """Raised when an anchor hash has no matching record in the cache."""

    def __init__(self, anchor_hash: str):
        self.anchor_hash = anchor_hash
        super().__init__(f"Anchor not found: {anchor_hash}")


@dataclass(frozen=True)
class AnchorRecord:
    """A single anchor record bound to a dossier-chain tip and chapter hash."""

    anchor_hash: str
    dossier_chain_tip: str
    preamble_chapter_hash: str
    verification_status: str
    sealed_at: str

    def to_dict(self) -> dict:
        return {
            "anchor_hash": self.anchor_hash,
            "dossier_chain_tip": self.dossier_chain_tip,
            "preamble_chapter_hash": self.preamble_chapter_hash,
            "verification_status": self.verification_status,
            "sealed_at": self.sealed_at,
        }

    @property
    def record_hash(self) -> str:
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode()).hexdigest()


class AnchorHashQuery:
    """Resolves anchor hashes against a local cache of AnchorRecord objects."""

    def __init__(self, records: Optional[List[AnchorRecord]] = None):
        self._cache: Dict[str, AnchorRecord] = {
            r.anchor_hash: r for r in (records or [])
        }

    def add_record(self, record: AnchorRecord) -> None:
        if record.anchor_hash in self._cache:
            raise ValueError(f"Duplicate anchor hash: {record.anchor_hash}")
        self._cache[record.anchor_hash] = record

    def query(self, anchor_hash: str) -> AnchorRecord:
        """Return the AnchorRecord for the given hash, or raise AnchorNotFound."""
        if anchor_hash not in self._cache:
            raise AnchorNotFound(anchor_hash)
        return self._cache[anchor_hash]

    def query_batch(self, anchor_hashes: List[str]) -> Dict[str, Optional[AnchorRecord]]:
        """Batch variant: returns a dict keyed by hash with per-entry status."""
        results: Dict[str, Optional[AnchorRecord]] = {
            h: None for h in anchor_hashes
        }
        for h in anchor_hashes:
            if h in self._cache:
                results[h] = self._cache[h]
        return results

    @property
    def cache_size(self) -> int:
        return len(self._cache)

    def seal(self) -> str:
        """Deterministic seal over the entire cache in insertion order."""
        entries = [r.to_dict() for r in self._cache.values()]
        payload = json.dumps(entries, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode()).hexdigest()
