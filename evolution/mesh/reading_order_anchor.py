"""Reading-order anchor: binds the dossier-chain tip hash to the preamble's
first chapter hash, making the preamble's own text self-auditing.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, Optional


class AnchorError(Exception):
    """Raised when the reading-order anchor is invalid."""


def _canon(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ReadingOrderAnchor:
    """Binds dossier-chain tip to preamble chapter hash."""

    dossier_chain_tip_hash: str
    preamble_chapter_hash: str
    chain_length: int

    def __post_init__(self) -> None:
        if not self.dossier_chain_tip_hash:
            raise AnchorError("dossier_chain_tip_hash must be non-empty")
        if not self.preamble_chapter_hash:
            raise AnchorError("preamble_chapter_hash must be non-empty")
        if self.chain_length < 0:
            raise AnchorError("chain_length must be non-negative")

    def canonical_hash(self) -> str:
        payload = {
            "dossier_chain_tip_hash": self.dossier_chain_tip_hash,
            "preamble_chapter_hash": self.preamble_chapter_hash,
            "chain_length": self.chain_length,
        }
        return _sha256(_canon(payload))


@dataclass(frozen=True)
class AnchorRecord:
    """Sealed anchor record with timestamp."""

    anchor: ReadingOrderAnchor
    sealed_at: str
    record_hash: str = ""

    def __post_init__(self) -> None:
        if not self.sealed_at:
            raise AnchorError("sealed_at must be non-empty")
        object.__setattr__(
            self, "record_hash", self._compute_hash()
        )

    def _compute_hash(self) -> str:
        payload = {
            "anchor_hash": self.anchor.canonical_hash(),
            "sealed_at": self.sealed_at,
        }
        return _sha256(_canon(payload))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dossier_chain_tip_hash": self.anchor.dossier_chain_tip_hash,
            "preamble_chapter_hash": self.anchor.preamble_chapter_hash,
            "chain_length": self.anchor.chain_length,
            "sealed_at": self.sealed_at,
            "record_hash": self.record_hash,
        }


class AnchorVerifier:
    """Recomputes the anchor independently."""

    @staticmethod
    def verify(record: AnchorRecord) -> bool:
        recomputed_anchor = record.anchor.canonical_hash()
        recomputed_record = _sha256(
            _canon(
                {
                    "anchor_hash": recomputed_anchor,
                    "sealed_at": record.sealed_at,
                }
            )
        )
        return recomputed_record == record.record_hash

    @staticmethod
    def verify_tip_binding(
        record: AnchorRecord, expected_tip: str, expected_chapter: str
    ) -> bool:
        return (
            record.anchor.dossier_chain_tip_hash == expected_tip
            and record.anchor.preamble_chapter_hash == expected_chapter
        )


class AnchorMarkdownRenderer:
    """Zero-JavaScript markdown for the anchor record."""

    @staticmethod
    def render(record: AnchorRecord) -> str:
        lines = [
            "# Reading-Order Anchor",
            "",
            f"**Dossier-chain tip:** `{record.anchor.dossier_chain_tip_hash[:16]}...`",
            f"**Preamble chapter hash:** `{record.anchor.preamble_chapter_hash[:16]}...`",
            f"**Chain length:** {record.anchor.chain_length}",
            f"**Sealed at:** {record.sealed_at}",
            "",
            f"_Record hash: `{record.record_hash[:16]}...`_",
        ]
        return "\n".join(lines)
