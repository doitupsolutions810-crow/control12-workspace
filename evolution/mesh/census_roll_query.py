"""Census roll query over the ratification-brief cross-reference index.

Wraps RatificationBriefCrossref and exposes election-ID keyed lookups
returning paired ratification and brief dossier hashes with sequence numbers.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional


class CensusRollNotFound(KeyError):
    """Raised when an election ID has no paired entry in the roll."""


@dataclass(frozen=True)
class CensusRollEntry:
    election_id: str
    ratification_dossier_hash: str
    brief_dossier_hash: str
    sequence_number: int
    sealed_at: str

    def entry_hash(self) -> str:
        payload = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode()).hexdigest()


class CensusRollQuery:
    """Query interface over a ratification-brief cross-reference index."""

    def __init__(self, crossref_index: dict):
        if not isinstance(crossref_index, dict) or not crossref_index:
            raise ValueError("crossref index must be a non-empty dict")
        self._index = dict(crossref_index)
        self._validate_index()

    def _validate_index(self) -> None:
        seen_elections = set()
        for election_id, entry in self._index.items():
            if not election_id or not isinstance(election_id, str):
                raise ValueError("election ID must be a non-empty string")
            if election_id in seen_elections:
                raise ValueError(f"duplicate election ID: {election_id}")
            seen_elections.add(election_id)
            required = {"ratification_dossier_hash", "brief_dossier_hash",
                        "sequence_number", "sealed_at"}
            if not required.intersection(entry.keys()) == required:
                raise ValueError(f"entry for {election_id} missing required fields")
            if not isinstance(entry["sequence_number"], int) or entry["sequence_number"] < 0:
                raise ValueError(f"invalid sequence number for {election_id}")

    def query(self, election_id: str) -> CensusRollEntry:
        if election_id not in self._index:
            raise CensusRollNotFound(election_id)
        raw = self._index[election_id]
        return CensusRollEntry(
            election_id=election_id,
            ratification_dossier_hash=raw["ratification_dossier_hash"],
            brief_dossier_hash=raw["brief_dossier_hash"],
            sequence_number=raw["sequence_number"],
            sealed_at=raw["sealed_at"],
        )

    def batch_query(self, election_ids: List[str]) -> Dict[str, Optional[CensusRollEntry]]:
        if len(election_ids) != len(set(election_ids)):
            raise ValueError("duplicate election IDs in batch query")
        results = []
        for eid in election_ids:
            try:
                results.append((eid, self.query(eid)))
            except CensusRollNotFound:
                results.append((eid, None))
        return dict(results)

    def seal(self) -> str:
        entries = sorted(
            (self.query(eid) for eid in self._index),
            key=lambda e: e.sequence_number,
        )
        payload = json.dumps(
            [asdict(e) for e in entries], sort_keys=True, separators=(",", ":")
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def to_markdown(self) -> str:
        entries = sorted(
            (self.query(eid) for eid in self._index),
            key=lambda e: e.sequence_number,
        )
        lines = ["# Census Roll", "", "| Election ID | Ratification Hash | Brief Hash | Seq | Sealed At |", "|---|---|---|---|---|"]
        for e in entries:
            lines.append(
                f"| {e.election_id} | {e.ratification_dossier_hash[:12]} | "
                f"{e.brief_dossier_hash[:12]} | {e.sequence_number} | {e.sealed_at} |"
            )
        if "<script" in "\n".join(lines).lower():
            raise ValueError("script tag detected in markdown")
        return "\n".join(lines)
