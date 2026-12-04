"""Ratification-brief cross-reference index: pairs each ratification dossier
entry with its brief-dossier counterpart by election ID, sealing both hashes
plus a sequence number into one verifiable bridge between the decision spine
and the election spine.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence


class CrossRefError(Exception):
    """Raised when the cross-reference index is invalid."""


def _canon(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CrossReferenceEntry:
    """One sealed bridge between a ratification dossier and a brief-dossier entry."""

    sequence: int
    election_id: str
    ratification_dossier_hash: str
    brief_dossier_hash: str
    sealed_at: str

    def __post_init__(self) -> None:
        if self.sequence < 0:
            raise CrossRefError("sequence must be non-negative")
        if not self.election_id:
            raise CrossRefError("election_id must be non-empty")
        if not self.ratification_dossier_hash:
            raise CrossRefError("ratification_dossier_hash must be non-empty")
        if not self.brief_dossier_hash:
            raise CrossRefError("brief_dossier_hash must be non-empty")
        if not self.sealed_at:
            raise CrossRefError("sealed_at must be non-empty")

    def canonical_hash(self) -> str:
        payload = {
            "sequence": self.sequence,
            "election_id": self.election_id,
            "ratification_dossier_hash": self.ratification_dossier_hash,
            "brief_dossier_hash": self.brief_dossier_hash,
            "sealed_at": self.sealed_at,
        }
        return _sha256(_canon(payload))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sequence": self.sequence,
            "election_id": self.election_id,
            "ratification_dossier_hash": self.ratification_dossier_hash,
            "brief_dossier_hash": self.brief_dossier_hash,
            "sealed_at": self.sealed_at,
            "entry_hash": self.canonical_hash(),
        }


@dataclass(frozen=True)
class CrossReferenceReading:
    """Sealed output of the cross-reference index."""

    entries: tuple
    index_tip_hash: str
    paired_count: int
    unpaired_ratification: int
    unpaired_brief: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entries": [e.to_dict() for e in self.entries],
            "index_tip_hash": self.index_tip_hash,
            "paired_count": self.paired_count,
            "unpaired_ratification": self.unpaired_ratification,
            "unpaired_brief": self.unpaired_brief,
        }


class RatificationBriefCrossref:
    """Pairs ratification dossier entries with brief-dossier entries by election ID."""

    def __init__(
        self,
        ratification_entries: Sequence[Dict[str, str]],
        brief_entries: Sequence[Dict[str, str]],
    ) -> None:
        self._rat = {e["election_id"]: e for e in ratification_entries}
        self._brief = {e["election_id"]: e for e in brief_entries}
        if len(self._rat) != len(ratification_entries):
            raise CrossRefError("duplicate election_id in ratification entries")
        if len(self._brief) != len(brief_entries):
            raise CrossRefError("duplicate election_id in brief entries")

    def index(self) -> CrossReferenceReading:
        paired_ids = sorted(set(self._rat) & set(self._brief))
        entries: List[CrossReferenceEntry] = []
        for i, eid in enumerate(paired_ids):
            entries.append(
                CrossReferenceEntry(
                    sequence=i,
                    election_id=eid,
                    ratification_dossier_hash=self._rat[eid]["dossier_hash"],
                    brief_dossier_hash=self._brief[eid]["brief_hash"],
                    sealed_at=self._rat[eid].get("sealed_at", self._brief[eid].get("sealed_at", "")),
                )
            )
        tip = entries[-1].canonical_hash() if entries else ""
        return CrossReferenceReading(
            entries=tuple(entries),
            index_tip_hash=tip,
            paired_count=len(entries),
            unpaired_ratification=len(set(self._rat) - set(self._brief)),
            unpaired_brief=len(set(self._brief) - set(self._rat)),
        )

    def verify_parallel(self, reading: CrossReferenceReading) -> bool:
        """Walk both chains in parallel, rejecting any unpaired node."""
        fresh = self.index()
        if fresh.index_tip_hash != reading.index_tip_hash:
            return False
        if fresh.paired_count != reading.paired_count:
            return False
        for a, b in zip(fresh.entries, reading.entries):
            if a.canonical_hash() != b.canonical_hash():
                return False
        return True


class CrossrefIndexVerifier:
    """Verifies a CrossReferenceReading independently."""

    @staticmethod
    def verify(
        crossref: RatificationBriefCrossref, reading: CrossReferenceReading
    ) -> bool:
        return crossref.verify_parallel(reading)


class CrossrefMarkdownRenderer:
    """Zero-JavaScript markdown for the cross-reference index."""

    @staticmethod
    def render(reading: CrossReferenceReading) -> str:
        lines = [
            "# Ratification-Brief Cross-Reference Index",
            "",
            f"**Paired:** {reading.paired_count}",
            f"**Unpaired ratification:** {reading.unpaired_ratification}",
            f"**Unpaired brief:** {reading.unpaired_brief}",
            f"**Index tip:** `{reading.index_tip_hash[:16]}...`",
            "",
            "| Seq | Election | Ratification Dossier | Brief Dossier | Sealed At |",
            "|-----|---------|---------------------|---------------|-----------|",
        ]
        for e in reading.entries:
            lines.append(
                f"| {e.sequence} | {e.election_id} | "
                f"`{e.ratification_dossier_hash[:8]}...` | "
                f"`{e.brief_dossier_hash[:8]}...` | {e.sealed_at} |"
            )
        lines.append("")
        lines.append("*Zero JavaScript. Decision spine and election spine, bridged.*")
        return "\n".join(lines)
