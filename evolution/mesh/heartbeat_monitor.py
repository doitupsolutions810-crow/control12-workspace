"""Heartbeat monitor: public visibility of chamber ratification cadence.

Reads the seal chain timeline's entry timestamps, computes gaps between
consecutive seals, and surfaces widening gaps as a public warning before
the silence-triggered mandate weighting fires. Gives stewards a chance to
re-engage voluntarily.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional, Sequence, Tuple


def _sha256(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SealTimestamp:
    """One ratification seal's timestamp in the chain."""
    tag: str
    sealed_at: datetime
    prior_tag: str

    def iso(self) -> str:
        return self.sealed_at.astimezone(timezone.utc).isoformat()


@dataclass(frozen=True)
class GapReading:
    """Gap between two consecutive seals."""
    newer_tag: str
    older_tag: str
    gap_seconds: float
    median_seconds: float
    threshold_seconds: float
    is_silence: bool


@dataclass(frozen=True)
class HeartbeatReading:
    """Full heartbeat assessment for a seal chain."""
    gaps: List[GapReading]
    rolling_median_seconds: float
    silence_flags: List[GapReading]
    widest_gap_seconds: float
    chain_length: int

    @property
    def is_healthy(self) -> bool:
        return len(self.silence_flags) == 0


class HeartbeatMonitor:
    """Computes chamber-silence signals from seal chain timestamps.

    A gap exceeding twice the rolling median is flagged as chamber silence.
    The monitor is read-only over the timeline — it never mutates seals.
    """

    def __init__(self, entries: Sequence[SealTimestamp]) -> None:
        if len(entries) < 2:
            self._entries = list(entries)
        else:
            # chronological order
            self._entries = sorted(entries, key=lambda e: e.sealed_at)

    def assess(self) -> HeartbeatReading:
        if len(self._entries) < 3:
            return HeartbeatReading(
                gaps=[],
                rolling_median_seconds=0.0,
                silence_flags=[],
                widest_gap_seconds=0.0,
                chain_length=len(self._entries),
            )
        gaps: List[GapReading] = []
        for i in range(1, len(self._entries)):
            delta = (
                self._entries[i].sealed_at - self._entries[i - 1].sealed_at
            ).total_seconds()
            gaps.append(
                GapReading(
                    newer_tag=self._entries[i].tag,
                    older_tag=self._entries[i - 1].tag,
                    gap_seconds=delta,
                    median_seconds=0.0,  # filled below
                    threshold_seconds=0.0,
                    is_silence=False,
                )
            )
        gap_values = sorted(g.gap_seconds for g in gaps)
        n = len(gap_values)
        if n % 2 == 1:
            median = gap_values[n // 2]
        else:
            median = (gap_values[n // 2 - 1] + gap_values[n // 2]) / 2.0
        threshold = 2.0 * median
        flagged: List[GapReading] = []
        resolved: List[GapReading] = []
        for g in gaps:
            is_silence = g.gap_seconds > threshold and median > 0
            resolved.append(
                GapReading(
                    newer_tag=g.newer_tag,
                    older_tag=g.older_tag,
                    gap_seconds=g.gap_seconds,
                    median_seconds=median,
                    threshold_seconds=threshold,
                    is_silence=is_silence,
                )
            )
            if is_silence:
                flagged.append(resolved[-1])
        widest = max((g.gap_seconds for g in resolved), default=0.0)
        return HeartbeatReading(
            gaps=resolved,
            rolling_median_seconds=median,
            silence_flags=flagged,
            widest_gap_seconds=widest,
            chain_length=len(self._entries),
        )


class HeartbeatMonitorVerifier:
    """Recomputes the heartbeat reading and rejects tampering."""

    @staticmethod
    def verify(entries: Sequence[SealTimestamp], claimed_seal: str) -> bool:
        monitor = HeartbeatMonitor(entries)
        reading = monitor.assess()
        payload = HeartbeatMonitorVerifier._canonical(reading)
        return _sha256(payload) == claimed_seal

    @staticmethod
    def seal(reading: HeartbeatReading) -> str:
        return _sha256(HeartbeatMonitorVerifier._canonical(reading))

    @staticmethod
    def _canonical(reading: HeartbeatReading) -> str:
        obj = {
            "chain_length": reading.chain_length,
            "is_healthy": reading.is_healthy,
            "rolling_median_seconds": reading.rolling_median_seconds,
            "widest_gap_seconds": reading.widest_gap_seconds,
            "silence_count": len(reading.silence_flags),
            "gaps": [
                {
                    "newer": g.newer_tag,
                    "older": g.older_tag,
                    "gap": g.gap_seconds,
                    "silence": g.is_silence,
                }
                for g in reading.gaps
            ],
        }
        return json.dumps(obj, sort_keys=True, separators=(",", ":"))


class HeartbeatMarkdownRenderer:
    """Zero-JavaScript markdown for the audit page heartbeat section."""

    @staticmethod
    def render(reading: HeartbeatReading) -> str:
        lines = ["# Chamber Heartbeat", ""]
        if reading.chain_length < 3:
            lines.append(
                f"_Chain too short to compute gaps ({reading.chain_length} seals)."
                " Minimum three required._"
            )
            return "\n".join(lines)
        status = "HEALTHY" if reading.is_healthy else "SILENCE DETECTED"
        lines.append(f"**Status:** {status}")
        lines.append(f"**Rolling median gap:** {reading.rolling_median_seconds:.0f}s")
        lines.append(f"**Widest gap:** {reading.widest_gap_seconds:.0f}s")
        lines.append(f"**Silence flags:** {len(reading.silence_flags)}")
        lines.append("")
        lines.append("| Newer | Older | Gap (s) | Silence |")
        lines.append("|-------|-------|---------|--------|")
        for g in reading.gaps:
            flag = "YES" if g.is_silence else "no"
            lines.append(
                f"| {g.newer_tag} | {g.older_tag} | {g.gap_seconds:.0f} | {flag} |"
            )
        lines.append("")
        lines.append(
            f"_Seal: `{HeartbeatMonitorVerifier.seal(reading)}`_"
        )
        return "\n".join(lines)
