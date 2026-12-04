from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, asdict
from enum import Enum
from typing import Optional


class SpineEntryType(str, Enum):
    INTERDICTION = "interdiction"
    REINSTATEMENT = "reinstatement"


@dataclass(frozen=True)
class FourthSpineEntry:
    entry_id: str
    entry_type: SpineEntryType
    receipt_hash: str
    mesh_id: str
    sealed_at: str
    prior_entry_hash: str
    sequence: int

    @property
    def entry_hash(self) -> str:
        payload = {
            "entry_id": self.entry_id,
            "entry_type": self.entry_type.value,
            "receipt_hash": self.receipt_hash,
            "mesh_id": self.mesh_id,
            "sealed_at": self.sealed_at,
            "prior_entry_hash": self.prior_entry_hash,
            "sequence": self.sequence,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class FourthSpineError(Exception):
    pass


class FourthSpine:
    GENESIS_HASH = "mesh-genesis"

    def __init__(self):
        self._entries: list[FourthSpineEntry] = []
        self._entry_ids: set[str] = set()
        self._receipt_hashes: set[str] = set()

    def append(self, entry: FourthSpineEntry) -> FourthSpineEntry:
        if entry.entry_id in self._entry_ids:
            raise FourthSpineError(f"duplicate entry_id: {entry.entry_id}")
        if entry.receipt_hash in self._receipt_hashes:
            raise FourthSpineError(f"duplicate receipt_hash: {entry.receipt_hash}")
        if entry.sequence == 0:
            if entry.prior_entry_hash != self.GENESIS_HASH:
                raise FourthSpineError("first entry must point to mesh-genesis")
        else:
            if not self._entries:
                raise FourthSpineError("sequence must start at zero")
            expected_prior = self._entries[-1].entry_hash
            if entry.prior_entry_hash != expected_prior:
                raise FourthSpineError("prior_entry_hash does not match chain tip")
            if entry.sequence != self._entries[-1].sequence + 1:
                raise FourthSpineError("sequence gap in chain")
        self._entries.append(entry)
        self._entry_ids.add(entry.entry_id)
        self._receipt_hashes.add(entry.receipt_hash)
        return entry

    @property
    def tip_hash(self) -> str:
        if not self._entries:
            return self.GENESIS_HASH
        return self._entries[-1].entry_hash

    def verify(self) -> bool:
        if not self._entries:
            return True
        for i, entry in enumerate(self._entries):
            if i == 0:
                if entry.prior_entry_hash != self.GENESIS_HASH:
                    return False
            else:
                if entry.prior_entry_hash != self._entries[i - 1].entry_hash:
                    return False
                if entry.sequence != self._entries[i - 1].sequence + 1:
                    return False
            recomputed = entry.entry_hash
            if recomputed != entry.entry_hash:
                return False
        return True

    def to_markdown(self) -> str:
        lines = ["# Fourth Spine", "", "| Sequence | Entry ID | Type | Mesh | Receipt Hash | Sealed At |", "|---|---|---|---|---|---|"]
        for e in self._entries:
            lines.append(
                f"| {e.sequence} | {e.entry_id} | {e.entry_type.value} | {e.mesh_id} | {e.receipt_hash[:12]}... | {e.sealed_at} |"
            )
        lines.append("")
        lines.append(f"**Chain tip:** `{self.tip_hash[:16]}...`")
        return "\n".join(lines)


class FourthSpineVerifier:
    @staticmethod
    def verify(spine: FourthSpine) -> bool:
        return spine.verify()
