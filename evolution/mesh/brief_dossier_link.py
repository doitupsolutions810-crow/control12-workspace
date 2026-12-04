"""Brief-to-dossier link: seal pre-election briefs into the ratification dossier chain.

A PreElectionBrief is not just published — it becomes a first-class entry in the
RatificationDossierChainIndex, chained from mesh-genesis forward with its own
prior-entry pointer, so the election archive and the ratification record are one
traversable spine.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


class BriefDossierLinkError(Exception):
    """Raised when a brief-dossier link fails validation."""


def _canon(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class BriefDossierEntry:
    """One sealed link between a pre-election brief and the dossier chain."""

    entry_id: str
    brief_hash: str
    election_id: str
    dossier_chain_tip: str
    prior_entry_hash: Optional[str]
    sealed_at: str

    def __post_init__(self) -> None:
        if not self.entry_id:
            raise BriefDossierLinkError("entry_id must be non-empty")
        if not self.brief_hash:
            raise BriefDossierLinkError("brief_hash must be non-empty")
        if not self.election_id:
            raise BriefDossierLinkError("election_id must be non-empty")
        if not self.dossier_chain_tip:
            raise BriefDossierLinkError("dossier_chain_tip must be non-empty")
        if not self.sealed_at:
            raise BriefDossierLinkError("sealed_at must be non-empty")
        if self.prior_entry_hash is not None and not self.prior_entry_hash:
            raise BriefDossierLinkError("prior_entry_hash must be non-empty when provided")

    @property
    def entry_hash(self) -> str:
        payload = {
            "entry_id": self.entry_id,
            "brief_hash": self.brief_hash,
            "election_id": self.election_id,
            "dossier_chain_tip": self.dossier_chain_tip,
            "prior_entry_hash": self.prior_entry_hash,
            "sealed_at": self.sealed_at,
        }
        return _sha256(_canon(payload))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "brief_hash": self.brief_hash,
            "election_id": self.election_id,
            "dossier_chain_tip": self.dossier_chain_tip,
            "prior_entry_hash": self.prior_entry_hash,
            "sealed_at": self.sealed_at,
            "entry_hash": self.entry_hash,
        }


@dataclass
class BriefDossierChain:
    """Chronological chain of brief-dossier links from mesh-genesis forward."""

    entries: List[BriefDossierEntry] = field(default_factory=list)

    def append(self, entry: BriefDossierEntry) -> None:
        if self.entries:
            expected_prior = self.entries[-1].entry_hash
            if entry.prior_entry_hash != expected_prior:
                raise BriefDossierLinkError(
                    f"prior_entry_hash mismatch: expected {expected_prior}, "
                    f"got {entry.prior_entry_hash}"
                )
        else:
            if entry.prior_entry_hash is not None:
                raise BriefDossierLinkError(
                    "first entry must have prior_entry_hash=None (mesh-genesis)"
                )
        # reject duplicate entry IDs
        for existing in self.entries:
            if existing.entry_id == entry.entry_id:
                raise BriefDossierLinkError(f"duplicate entry_id: {entry.entry_id}")
        # reject duplicate brief hashes
        for existing in self.entries:
            if existing.brief_hash == entry.brief_hash:
                raise BriefDossierLinkError(f"duplicate brief_hash: {entry.brief_hash}")
        self.entries.append(entry)

    @property
    def tip_hash(self) -> Optional[str]:
        if not self.entries:
            return None
        return self.entries[-1].entry_hash

    @property
    def chain_length(self) -> int:
        return len(self.entries)

    def verify(self) -> bool:
        """Recompute every entry hash and walk the prior-entry chain."""
        for i, entry in enumerate(self.entries):
            recomputed = entry.entry_hash
            # re-derive from fields to confirm determinism
            payload = {
                "entry_id": entry.entry_id,
                "brief_hash": entry.brief_hash,
                "election_id": entry.election_id,
                "dossier_chain_tip": entry.dossier_chain_tip,
                "prior_entry_hash": entry.prior_entry_hash,
                "sealed_at": entry.sealed_at,
            }
            if _sha256(_canon(payload)) != recomputed:
                return False
            if i == 0:
                if entry.prior_entry_hash is not None:
                    return False
            else:
                if entry.prior_entry_hash != self.entries[i - 1].entry_hash:
                    return False
        return True

    def to_markdown(self) -> str:
        lines = ["# Brief-Dossier Chain", "", "| Entry | Election | Brief Hash | Prior | Sealed At |", "|---|---|---|---|---|"]
        for entry in self.entries:
            prior = entry.prior_entry_hash[:12] + "..." if entry.prior_entry_hash else "mesh-genesis"
            lines.append(
                f"| {entry.entry_id} | {entry.election_id} | "
                f"{entry.brief_hash[:12]}... | {prior} | {entry.sealed_at} |"
            )
        lines.append("")
        lines.append(f"**Chain tip:** `{self.tip_hash}`")
        lines.append(f"**Length:** {self.chain_length}")
        return "\n".join(lines)


class BriefDossierLinkVerifier:
    """Verifies a BriefDossierChain independently."""

    @staticmethod
    def verify(chain: BriefDossierChain) -> bool:
        return chain.verify()
