"""Threshold-change timeline for the public audit page.

Every threshold amendment the chamber ratifies becomes a dated, sealed
entry on the public audit page. Third parties can see at a glance
whether the mesh is learning to trust its alarms or silencing them.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class ThresholdEntry:
    """One threshold amendment on the timeline."""
    entry_id: str
    timestamp: str
    threshold_name: str
    previous_value: float
    new_value: float
    direction: str  # "raised" or "lowered"
    review_session_id: str
    verdict: str  # "justified" or "overzealous"
    lockout_count: int
    rationale_hash: str

    def payload(self) -> dict:
        return {
            "entry_id": self.entry_id,
            "timestamp": self.timestamp,
            "threshold_name": self.threshold_name,
            "previous_value": self.previous_value,
            "new_value": self.new_value,
            "direction": self.direction,
            "review_session_id": self.review_session_id,
            "verdict": self.verdict,
            "lockout_count": self.lockout_count,
            "rationale_hash": self.rationale_hash,
        }

    def hash(self) -> str:
        canonical = json.dumps(self.payload(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass
class ThresholdTimelineSeal:
    """Sealed snapshot of the full timeline."""
    seal_hash: str
    entry_count: int
    latest_entry_hash: str
    generated_at: str


class ThresholdChangeTimeline:
    """Ordered, sealed record of every threshold amendment."""

    def __init__(self) -> None:
        self._entries: list[ThresholdEntry] = []

    def append(self, entry: ThresholdEntry) -> ThresholdEntry:
        if entry.direction not in ("raised", "lowered"):
            raise ValueError(f"invalid direction: {entry.direction}")
        if entry.verdict not in ("justified", "overzealous"):
            raise ValueError(f"invalid verdict: {entry.verdict}")
        # Consistency: justified lockouts raise sensitivity; overzealous lower it.
        if entry.verdict == "justified" and entry.direction != "raised":
            raise ValueError("justified verdict requires raised direction")
        if entry.verdict == "overzealous" and entry.direction != "lowered":
            raise ValueError("overzealous verdict requires lowered direction")
        self._entries.append(entry)
        # Keep chronological order.
        self._entries.sort(key=lambda e: e.timestamp)
        return entry

    def entries(self) -> list[ThresholdEntry]:
        return list(self._entries)

    def for_threshold(self, name: str) -> list[ThresholdEntry]:
        return [e for e in self._entries if e.threshold_name == name]

    def trend(self, name: str) -> Optional[str]:
        """Net direction across all amendments for one threshold."""
        subset = self.for_threshold(name)
        if not subset:
            return None
        raised = sum(1 for e in subset if e.direction == "raised")
        lowered = sum(1 for e in subset if e.direction == "lowered")
        if raised > lowered:
            return "tightening"
        if lowered > raised:
            return "loosening"
        return "stable"

    def render_markdown(self) -> str:
        """Public-audit-page rendering: zero JS, zero auth."""
        lines = ["# Threshold Change Timeline", "", "| Date | Threshold | From | To | Direction | Verdict | Lockouts | Review |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        for e in self._entries:
            lines.append(
                f"| {e.timestamp[:10]} | {e.threshold_name} | {e.previous_value} | "
                f"{e.new_value} | {e.direction} | {e.verdict} | {e.lockout_count} | {e.review_session_id} |"
            )
        if not self._entries:
            lines.append("| — | — | — | — | — | — | — | — |")
        lines.append("")
        lines.append(f"_Seal: {self.seal().seal_hash[:16]}…_")
        return "\n".join(lines)

    def seal(self) -> ThresholdTimelineSeal:
        if not self._entries:
            payload = {"entries": [], "count": 0}
        else:
            payload = {
                "entries": [e.hash() for e in self._entries],
                "count": len(self._entries),
            }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return ThresholdTimelineSeal(
            seal_hash=hashlib.sha256(canonical.encode()).hexdigest(),
            entry_count=len(self._entries),
            latest_entry_hash=self._entries[-1].hash() if self._entries else "",
            generated_at=datetime.now(timezone.utc).isoformat(),
        )


class ThresholdTimelineVerifier:
    """Recomputes the timeline seal from raw entries."""

    @staticmethod
    def verify(entries: list[ThresholdEntry], claimed_seal: str) -> bool:
        timeline = ThresholdChangeTimeline()
        for e in entries:
            timeline.append(e)
        return timeline.seal().seal_hash == claimed_seal
