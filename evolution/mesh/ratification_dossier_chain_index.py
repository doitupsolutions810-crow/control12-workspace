"""RatificationDossierChainIndex — the preamble's canonical reading order.

Indexes every RatificationDossier as a sealed, ordered entry in the preamble's
primary text. Each dossier carries its vote record hash and any precondition
appendices (clearance, gap escalation, scar gate, waiver confidence, memory
floor). The index walks dossiers chronologically, validates the chain tip,
and renders a zero-JavaScript markdown reading order for the audit page.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import List, Optional, Sequence


class DossierChainError(Exception):
    """Raised when the dossier chain is invalid."""


@dataclass(frozen=True)
class DossierEntry:
    """One sealed ratification dossier in the chain."""

    sequence: int
    vote_record_hash: str
    dossier_hash: str
    appendix_count: int
    appendix_types: tuple
    sealed_at: str
    prior_entry_hash: Optional[str] = None

    def __post_init__(self):
        if self.sequence < 0:
            raise DossierChainError("sequence must be non-negative")
        if not self.vote_record_hash:
            raise DossierChainError("vote_record_hash must be non-empty")
        if not self.dossier_hash:
            raise DossierChainError("dossier_hash must be non-empty")
        if not self.sealed_at:
            raise DossierChainError("sealed_at must be non-empty")
        if self.appendix_count < 0:
            raise DossierChainError("appendix_count must be non-negative")
        if self.appendix_count != len(self.appendix_types):
            raise DossierChainError("appendix_count must match appendix_types length")

    def canonical_hash(self) -> str:
        payload = {
            "sequence": self.sequence,
            "vote_record_hash": self.vote_record_hash,
            "dossier_hash": self.dossier_hash,
            "appendix_count": self.appendix_count,
            "appendix_types": list(self.appendix_types),
            "sealed_at": self.sealed_at,
            "prior_entry_hash": self.prior_entry_hash,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()


@dataclass(frozen=True)
class DossierChainReading:
    """Sealed output of the chain index."""

    entries: tuple
    chain_tip_hash: str
    total_dossiers: int
    total_appendices: int
    reading_order_hash: str

    def to_dict(self) -> dict:
        return {
            "entries": [
                {
                    "sequence": e.sequence,
                    "vote_record_hash": e.vote_record_hash,
                    "dossier_hash": e.dossier_hash,
                    "appendix_count": e.appendix_count,
                    "appendix_types": list(e.appendix_types),
                    "sealed_at": e.sealed_at,
                    "prior_entry_hash": e.prior_entry_hash,
                    "entry_hash": e.canonical_hash(),
                }
                for e in self.entries
            ],
            "chain_tip_hash": self.chain_tip_hash,
            "total_dossiers": self.total_dossiers,
            "total_appendices": self.total_appendices,
            "reading_order_hash": self.reading_order_hash,
        }


class RatificationDossierChainIndex:
    """Indexes ratification dossiers into the preamble's canonical reading order."""

    def __init__(self, entries: Sequence[DossierEntry]):
        self._entries = list(entries)
        self._validate_chain()

    def _validate_chain(self) -> None:
        if not self._entries:
            return
        # First entry must have no prior
        if self._entries[0].prior_entry_hash is not None:
            raise DossierChainError(
                "first entry must have no prior_entry_hash"
            )
        for i in range(1, len(self._entries)):
            prev = self._entries[i - 1]
            curr = self._entries[i]
            expected_prior = prev.canonical_hash()
            if curr.prior_entry_hash != expected_prior:
                raise DossierChainError(
                    f"entry {curr.sequence} prior_entry_hash does not match "
                    f"predecessor canonical hash"
                )
            if curr.sequence != prev.sequence + 1:
                raise DossierChainError(
                    f"entry sequence gap: expected {prev.sequence + 1}, "
                    f"got {curr.sequence}"
                )

    def reading(self) -> DossierChainReading:
        tip = ""
        if self._entries:
            tip = self._entries[-1].canonical_hash()
        total_appendices = sum(e.appendix_count for e in self._entries)
        order_payload = {
            "tip": tip,
            "count": len(self._entries),
            "total_appendices": total_appendices,
            "entry_hashes": [e.canonical_hash() for e in self._entries],
        }
        order_hash = hashlib.sha256(
            json.dumps(order_payload, sort_keys=True).encode("utf-8")
        ).hexdigest()
        return DossierChainReading(
            entries=tuple(self._entries),
            chain_tip_hash=tip,
            total_dossiers=len(self._entries),
            total_appendices=total_appendices,
            reading_order_hash=order_hash,
        )

    def render_markdown(self) -> str:
        reading = self.reading()
        lines = [
            "# Ratification Dossier Chain — Canonical Reading Order",
            "",
            f"**Total dossiers:** {reading.total_dossiers}",
            f"**Total appendices:** {reading.total_appendices}",
            f"**Chain tip:** `{reading.chain_tip_hash[:16]}...`",
            f"**Reading order hash:** `{reading.reading_order_hash[:16]}...`",
            "",
            "| Seq | Vote Record | Dossier Hash | Appendices | Types | Sealed At | Prior |",
            "|-----|------------|--------------|------------|-------|-----------|-------|",
        ]
        for e in reading.entries:
            types_str = ", ".join(e.appendix_types) if e.appendix_types else "—"
            prior_str = (
                e.prior_entry_hash[:8] + "..."
                if e.prior_entry_hash
                else "mesh-genesis"
            )
            lines.append(
                f"| {e.sequence} | `{e.vote_record_hash[:8]}...` | "
                f"`{e.dossier_hash[:8]}...` | {e.appendix_count} | "
                f"{types_str} | {e.sealed_at} | `{prior_str}` |"
            )
        lines.append("")
        lines.append(
            "*Zero JavaScript. Every dossier sealed, every appendix bound.*"
        )
        return "\n".join(lines)


class DossierChainIndexVerifier:
    """Verifies a DossierChainReading against the index."""

    @staticmethod
    def verify(index: RatificationDossierChainIndex, reading: DossierChainReading) -> bool:
        try:
            fresh = index.reading()
        except DossierChainError:
            return False
        return (
            fresh.chain_tip_hash == reading.chain_tip_hash
            and fresh.total_dossiers == reading.total_dossiers
            and fresh.total_appendices == reading.total_appendices
            and fresh.reading_order_hash == reading.reading_order_hash
            and len(fresh.entries) == len(reading.entries)
        )
