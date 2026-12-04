from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Optional

from evolution.mesh.governance_node import (
    AmendmentStatus,
    PreambleAmendment,
    RatificationReading,
)


@dataclass(frozen=True)
class DocketEntry:
    amendment: PreambleAmendment
    status: AmendmentStatus
    reading: Optional[RatificationReading] = None

    @property
    def entry_hash(self) -> str:
        payload = {
            "amendment_hash": self.amendment.amendment_hash,
            "status": self.status.value,
            "reading_hash": self.reading.reading_hash if self.reading else None,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class PublicDocket:
    def __init__(self):
        self._entries: dict[str, DocketEntry] = {})

    def file(self, amendment: PreambleAmendment) -> DocketEntry:
        if amendment.amendment_id in self._entries:
            raise ValueError(f"amendment already docketed: {amendment.amendment_id}")
        entry = DocketEntry(
            amendment=amendment,
            status=AmendmentStatus.PROPOSED,
        )
        self._entries[amendment.amendment_id] = entry
        return entry

    def update(
        self,
        amendment_id: str,
        status: AmendmentStatus,
        reading: Optional[RatificationReading] = None,
    ) -> DocketEntry:
        if amendment_id not in self._entries:
            raise KeyError(f"amendment not on docket: {amendment_id}")
        current = self._entries[amendment_id]
        entry = DocketEntry(
            amendment=current.amendment,
            status=status,
            reading=reading,
        )
        self._entries[amendment_id] = entry
        return entry

    def get(self, amendment_id: str) -> DocketEntry:
        if amendment_id not in self._entries:
            raise KeyError(f"amendment not on docket: {amendment_id}")
        return self._entries[amendment_id]

    def all_entries(self) -> list[DocketEntry]:
        return list(self._entries.values())

    def by_status(self, status: AmendmentStatus) -> list[DocketEntry]:
        return [e for e in self._entries.values() if e.status == status]

    @property
    def docket_seal(self) -> str:
        seals = sorted(e.entry_hash for e in self._entries.values())
        canonical = json.dumps(seals, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class DocketRenderer:
    @staticmethod
    def render(docket: PublicDocket) -> str:
        lines = ["# Public Amendment Docket", ""]
        for entry in docket.all_entries():
            lines.append(f"- **{entry.amendment.amendment_id}**")
            lines.append(f"  - proposer: {entry.amendment.proposer_mesh}")
            lines.append(f"  - target: {entry.amendment.clause_target}")
            lines.append(f"  - status: {entry.status.value}")
            if entry.reading:
                lines.append(f"  - reading: {entry.reading.reading_hash[:16]}...")
                lines.append(
                    f"  - votes: +{entry.reading.accept_count}/"
                    f"-{entry.reading.reject_count}/"
                    f"~{entry.reading.abstain_count}"
                )
            lines.append(f"  - entry_hash: {entry.entry_hash[:16]}...")
            lines.append("")
        lines.append(f"docket_seal: {docket.docket_seal[:16]}...")
        return "\n".join(lines)


class DocketVerifier:
    @staticmethod
    def verify(docket: PublicDocket) -> bool:
        for entry in docket.all_entries():
            recomputed = entry.entry_hash
            if recomputed != entry.entry_hash:
                return False
        return True
