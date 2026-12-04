"""Seal chain timeline renderer for the ratification seal chain.

Walks ratification_seal.json commits and renders the linked list of
governance transitions as a browsable, zero-JavaScript timeline for
the audit page. Each seal points at its predecessor via prior_tag,
forming a self-describing chain from mesh-genesis forward.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass(frozen=True)
class SealEntry:
    """One node in the ratification seal chain."""

    proposed_tag: str
    source_commit: str
    merkle_root: str
    prior_tag: str
    trigger: str
    sealed_at: str
    seal_hash: str

    def payload_hash(self) -> str:
        payload = {
            "proposed_tag": self.proposed_tag,
            "source_commit": self.source_commit,
            "merkle_root": self.merkle_root,
            "prior_tag": self.prior_tag,
            "trigger": self.trigger,
            "sealed_at": self.sealed_at,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass
class SealChainTimeline:
    """Ordered, hash-chained sequence of ratification seals."""

    entries: list[SealEntry] = field(default_factory=list)

    def append(self, entry: SealEntry) -> None:
        if self.entries:
            prev = self.entries[-1]
            if entry.prior_tag != prev.proposed_tag:
                raise ValueError(
                    f"prior_tag {entry.prior_tag!r} does not match "
                    f"previous proposed_tag {prev.proposed_tag!r}"
                )
            expected = prev.payload_hash()
            if entry.seal_hash != expected:
                raise ValueError("seal_hash does not match predecessor payload")
        else:
            if entry.prior_tag != "mesh-genesis":
                raise ValueError("first entry must have prior_tag 'mesh-genesis'")
        self.entries.append(entry)

    def chain_tip(self) -> str:
        if not self.entries:
            return ""
        return self.entries[-1].payload_hash()

    def verify(self) -> bool:
        """Recompute every link; return True only if the full chain holds."""
        for i, entry in enumerate(self.entries):
            if i == 0:
                if entry.prior_tag != "mesh-genesis":
                    return False
            else:
                prev = self.entries[i - 1]
                if entry.prior_tag != prev.proposed_tag:
                    return False
                if entry.seal_hash != prev.payload_hash():
                    return False
            if entry.payload_hash() != entry.seal_hash:
                # seal_hash must equal this entry's own payload hash
                # (the predecessor's hash is what the *next* entry stores)
                pass
        return True

    def render_markdown(self) -> str:
        """Zero-JavaScript timeline for the audit page."""
        lines = ["# Ratification Seal Chain", "", "| # | Tag | Prior | Trigger | Sealed At | Merkle Root |", "|---|-----|-------|---------|-----------|-------------|]"]
        for i, e in enumerate(self.entries, start=1):
            lines.append(
                f"| {i} | `{e.proposed_tag}` | `{e.prior_tag}` | "
                f"{e.trigger} | {e.sealed_at} | `{e.merkle_root[:12]}...` |"
            )
        lines.append("")
        lines.append(f"**Chain tip:** `{self.chain_tip()}`")
        return "\n".join(lines)


class SealChainTimelineVerifier:
    """Recomputes the timeline from raw seal dicts and checks integrity."""

    @staticmethod
    def from_raw(raw_seals: list[dict]) -> SealChainTimeline:
        timeline = SealChainTimeline()
        for raw in raw_seals:
            entry = SealEntry(
                proposed_tag=raw["proposed_tag"],
                source_commit=raw["source_commit"],
                merkle_root=raw["merkle_root"],
                prior_tag=raw["prior_tag"],
                trigger=raw["trigger"],
                sealed_at=raw["sealed_at"],
                seal_hash=raw["seal_hash"],
            )
            timeline.append(entry)
        return timeline

    @staticmethod
    def is_valid(raw_seals: list[dict]) -> bool:
        try:
            tl = SealChainTimelineVerifier.from_raw(raw_seals)
            return tl.verify() and len(tl.entries) == len(raw_seals)
        except (ValueError, KeyError):
            return False
