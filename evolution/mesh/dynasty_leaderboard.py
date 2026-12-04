"""Dynasty leaderboard: public ranking of certified steward lineages.

Reads DynastyCertification artifacts and LineageTracer output, ranks certified
dynasties by stability score, net drift containment, term count, and trust
multiplier. Seals the ranking deterministically so any auditor recomputes it.
Renders a markdown leaderboard for the public audit page.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class DynastyEntry:
    """One certified dynasty on the leaderboard."""
    governance_key: str
    stability_score: float
    net_drift: float
    term_count: int
    trust_multiplier: float
    certified_at: str
    certification_hash: str

    def to_dict(self) -> dict:
        return {
            "governance_key": self.governance_key,
            "stability_score": self.stability_score,
            "net_drift": self.net_drift,
            "term_count": self.term_count,
            "trust_multiplier": self.trust_multiplier,
            "certified_at": self.certified_at,
            "certification_hash": self.certification_hash,
        }


@dataclass
class LeaderboardRow:
    """Ranked row with composite score."""
    rank: int
    entry: DynastyEntry
    composite_score: float

    def to_dict(self) -> dict:
        return {
            "rank": self.rank,
            "governance_key": self.entry.governance_key,
            "stability_score": self.entry.stability_score,
            "net_drift": self.entry.net_drift,
            "term_count": self.entry.term_count,
            "trust_multiplier": self.entry.trust_multiplier,
            "composite_score": self.composite_score,
            "certified_at": self.entry.certified_at,
        }


@dataclass
class LeaderboardSeal:
    """Attested seal over the full ranking."""
    payload_hash: str
    row_count: int
    sealed_at: str
    top_governance_key: Optional[str]

    def to_dict(self) -> dict:
        return {
            "payload_hash": self.payload_hash,
            "row_count": self.row_count,
            "sealed_at": self.sealed_at,
            "top_governance_key": self.top_governance_key,
        }


class DynastyLeaderboard:
    """Ranks certified dynasties and seals the result."""

    STABILITY_WEIGHT = 0.40
    DRIFT_WEIGHT = 0.25
    TERM_WEIGHT = 0.20
    MULTIPLIER_WEIGHT = 0.15

    def __init__(self) -> None:
        self._entries: list[DynastyEntry] = []

    def add(self, entry: DynastyEntry) -> None:
        if entry.stability_score < 0 or entry.stability_score > 1:
            raise ValueError("stability_score must be in [0, 1]")
        if entry.trust_multiplier < 1:
            raise ValueError("trust_multiplier must be >= 1")
        if entry.term_count < 5:
            raise ValueError("term_count must be >= 5 for certification")
        self._entries.append(entry)

    def _composite(self, entry: DynastyEntry) -> float:
        drift_score = max(0.0, 1.0 - abs(entry.net_drift))
        term_score = min(1.0, entry.term_count / 10.0)
        multiplier_score = min(1.0, (entry.trust_multiplier - 1.0) / 2.0)
        return (
            self.STABILITY_WEIGHT * entry.stability_score
            + self.DRIFT_WEIGHT * drift_score
            + self.TERM_WEIGHT * term_score
            + self.MULTIPLIER_WEIGHT * multiplier_score
        )

    def rank(self) -> list[LeaderboardRow]:
        scored = sorted(
            self._entries,
            key=lambda e: self._composite(e),
            reverse=True,
        )
        return [
            LeaderboardRow(rank=i + 1, entry=e, composite_score=self._composite(e))
            for i, e in enumerate(scored)
        ]

    def seal(self) -> LeaderboardSeal:
        rows = self.rank()
        payload = json.dumps(
            [r.to_dict() for r in rows],
            sort_keys=True,
            separators=(",", ":"),
        )
        payload_hash = hashlib.sha256(payload.encode()).hexdigest()
        top_key = rows[0].entry.governance_key if rows else None
        return LeaderboardSeal(
            payload_hash=payload_hash,
            row_count=len(rows),
            sealed_at=datetime.now(timezone.utc).isoformat(),
            top_governance_key=top_key,
        )

    def render_markdown(self) -> str:
        rows = self.rank()
        lines = [
            "# Dynasty Leaderboard",
            "",
            "Certified steward lineages ranked by composite score: stability (40%),",
            "drift containment (25%), term depth (20%), trust multiplier (15%).",
            "",
            "| Rank | Governance Key | Stability | Net Drift | Terms | Multiplier | Score |",
            "|------|---------------|-----------|-----------|-------|------------|-------|",
        ]
        for r in rows:
            lines.append(
                f"| {r.rank} | `{r.entry.governance_key[:12]}...` | "
                f"{r.entry.stability_score:.2f} | {r.entry.net_drift:+.3f} | "
                f"{r.entry.term_count} | {r.entry.trust_multiplier:.2f} | "
                f"{r.composite_score:.3f} |"
            )
        if not rows:
            lines.append("| — | No certified dynasties | — | — | — | — | — |")
        seal = self.seal()
        lines.extend([
            "",
            f"**Seal:** `{seal.payload_hash[:16]}...`",
            f"**Rows:** {seal.row_count}",
            f"**Sealed at:** {seal.sealed_at}",
        ])
        return "\n".join(lines)


class LeaderboardVerifier:
    """Recomputes the leaderboard seal from raw entries."""

    @staticmethod
    def verify(entries: list[DynastyEntry], seal: LeaderboardSeal) -> bool:
        board = DynastyLeaderboard()
        for e in entries:
            board.add(e)
        recomputed = board.seal()
        return (
            recomputed.payload_hash == seal.payload_hash
            and recomputed.row_count == seal.row_count
            and recomputed.top_governance_key == seal.top_governance_key
        )
