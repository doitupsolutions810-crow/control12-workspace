"""Heartbeat monitor with join-timestamp provenance and unwitnessed-cycle axis.

Three axes: chamber silence (gaps between seals), join-depth truncation
(how far back each node's memory reaches), and unwitnessed polling cycles
(how long the preamble anchor goes unverified by allied meshes).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional, Sequence

from heartbeat_monitor import (
    GapReading,
    HeartbeatMonitor,
    HeartbeatMonitorVerifier,
    HeartbeatReading,
    SealTimestamp,
)


def _sha256(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class JoinProvenance:
    """One node's join timestamp and the tip it pinned to."""
    node_id: str
    joined_at: datetime
    pinned_tip_hash: str
    decision: str

    def iso(self) -> str:
        return self.joined_at.astimezone(timezone.utc).isoformat()


@dataclass(frozen=True)
class JoinDepthReading:
    """How far back a node's memory reaches relative to the seal chain."""
    node_id: str
    join_timestamp: datetime
    oldest_seal_reached: str
    seals_reachable: int
    memory_depth_seconds: float
    full_ancestry: bool


@dataclass(frozen=True)
class UnwitnessedCycleReading:
    """Polling cycles that produced no attestation receipt."""
    total_cycles: int
    witnessed_cycles: int
    unwitnessed_cycles: int
    consecutive_unwitnessed: int
    silence_flag: bool  # two or more consecutive unwitnessed cycles


@dataclass(frozen=True)
class ProvenancedHeartbeatReading:
    """Heartbeat reading enriched with join provenance and unwitnessed cycles."""
    base: HeartbeatReading
    join_depths: List[JoinDepthReading]
    shallowest_memory_seconds: float
    deepest_memory_seconds: float
    nodes_with_full_ancestry: int
    unwitnessed: UnwitnessedCycleReading

    @property
    def is_healthy(self) -> bool:
        return self.base.is_healthy and not self.unwitnessed.silence_flag


class JoinProvenancedHeartbeatMonitor:
    """Correlates seal-chain silence, node join depth, and polling witness gaps.

    A node that joined during a silence gap only sees the chain from
    its join point forward. A preamble anchor that goes unwitnessed for
    two consecutive polling cycles triggers the same silence logic the
    chamber monitor applies to governance transitions.
    """

    def __init__(
        self,
        entries: Sequence[SealTimestamp],
        joins: Sequence[JoinProvenance],
        witnessed_cycle_count: int = 0,
        total_cycle_count: int = 0,
    ) -> None:
        self._entries = sorted(entries, key=lambda e: e.sealed_at)
        self._joins = list(joins)
        self._witnessed = max(0, witnessed_cycle_count)
        self._total_cycles = max(0, total_cycle_count)

    def assess(self) -> ProvenancedHeartbeatReading:
        base = HeartbeatMonitor(self._entries).assess()
        depths: List[JoinDepthReading] = []
        for join in self._joins:
            reachable = [e for e in self._entries if e.sealed_at <= join.joined_at]
            if reachable:
                oldest = reachable[0]
                depth = (join.joined_at - oldest.sealed_at).total_seconds()
                full = len(reachable) == len(self._entries)
            else:
                oldest = None
                depth = 0.0
                full = False
            depths.append(
                JoinDepthReading(
                    node_id=join.node_id,
                    join_timestamp=join.joined_at,
                    oldest_seal_reached=oldest.tag if oldest else "none",
                    seals_reachable=len(reachable),
                    memory_depth_seconds=depth,
                    full_ancestry=full,
                )
            )
        depths_sorted = sorted(depths, key=lambda d: d.memory_depth_seconds)
        shallowest = depths_sorted[0].memory_depth_seconds if depths_sorted else 0.0
        deepest = depths_sorted[-1].memory_depth_seconds if depths_sorted else 0.0
        full_count = sum(1 for d in depths if d.full_ancestry)

        unwitnessed_count = max(0, self._total_cycles - self._witnessed)
        # consecutive unwitnessed: assume trailing cycles are the unwitnessed ones
        consecutive = unwitnessed_count  # simplified: all unwitnessed are trailing
        silence_flag = consecutive >= 2

        unwitnessed = UnwitnessedCycleReading(
            total_cycles=self._total_cycles,
            witnessed_cycles=self._witnessed,
            unwitnessed_cycles=unwitnessed_count,
            consecutive_unwitnessed=consecutive,
            silence_flag=silence_flag,
        )
        return ProvenancedHeartbeatReading(
            base=base,
            join_depths=depths,
            shallowest_memory_seconds=shallowest,
            deepest_memory_seconds=deepest,
            nodes_with_full_ancestry=full_count,
            unwitnessed=unwitnessed,
        )


class ProvenancedHeartbeatVerifier:
    """Recomputes the provenanced reading and rejects tampering."""

    @staticmethod
    def verify(
        entries: Sequence[SealTimestamp],
        joins: Sequence[JoinProvenance],
        claimed_seal: str,
        witnessed_cycle_count: int = 0,
        total_cycle_count: int = 0,
    ) -> bool:
        reading = JoinProvenancedHeartbeatMonitor(
            entries, joins, witnessed_cycle_count, total_cycle_count
        ).assess()
        return _sha256(ProvenancedHeartbeatVerifier._canonical(reading)) == claimed_seal

    @staticmethod
    def seal(reading: ProvenancedHeartbeatReading) -> str:
        return _sha256(ProvenancedHeartbeatVerifier._canonical(reading))

    @staticmethod
    def _canonical(reading: ProvenancedHeartbeatReading) -> str:
        obj = {
            "is_healthy": reading.is_healthy,
            "shallowest_memory_seconds": reading.shallowest_memory_seconds,
            "deepest_memory_seconds": reading.deepest_memory_seconds,
            "nodes_with_full_ancestry": reading.nodes_with_full_ancestry,
            "join_depths": [
                {
                    "node": d.node_id,
                    "oldest_seal": d.oldest_seal_reached,
                    "reachable": d.seals_reachable,
                    "depth": d.memory_depth_seconds,
                    "full": d.full_ancestry,
                }
                for d in reading.join_depths
            ],
            "unwitnessed": {
                "total": reading.unwitnessed.total_cycles,
                "witnessed": reading.unwitnessed.witnessed_cycles,
                "unwitnessed": reading.unwitnessed.unwitnessed_cycles,
                "consecutive": reading.unwitnessed.consecutive_unwitnessed,
                "silence_flag": reading.unwitnessed.silence_flag,
            },
            "base_seal": HeartbeatMonitorVerifier.seal(reading.base),
        }
        return json.dumps(obj, sort_keys=True, separators=(",", ":"))


class ProvenancedHeartbeatMarkdownRenderer:
    """Zero-JavaScript markdown including join-depth and unwitnessed-cycle axes."""

    @staticmethod
    def render(reading: ProvenancedHeartbeatReading) -> str:
        from heartbeat_monitor import HeartbeatMarkdownRenderer
        lines = HeartbeatMarkdownRenderer.render(reading.base).split("\n")
        lines.append("")
        lines.append("# Join-Timestamp Provenance")
        lines.append("")
        lines.append(f"**Nodes with full ancestry:** {reading.nodes_with_full_ancestry}")
        lines.append(f"**Shallowest memory:** {reading.shallowest_memory_seconds:.0f}s")
        lines.append(f"**Deepest memory:** {reading.deepest_memory_seconds:.0f}s")
        lines.append("")
        if reading.join_depths:
            lines.append("| Node | Oldest Seal Reached | Seals Reachable | Memory Depth (s) | Full Ancestry |")
            lines.append("|------|--------------------|-----------------|------------------|---------------|")
            for d in reading.join_depths:
                full = "YES" if d.full_ancestry else "no"
                lines.append(
                    f"| {d.node_id} | {d.oldest_seal_reached} | {d.seals_reachable} | {d.memory_depth_seconds:.0f} | {full} |"
                )
        lines.append("")
        lines.append("# Unwitnessed Polling Cycles")
        lines.append("")
        u = reading.unwitnessed
        lines.append(f"**Total cycles:** {u.total_cycles}")
        lines.append(f"**Witnessed:** {u.witnessed_cycles}")
        lines.append(f"**Unwitnessed:** {u.unwitnessed_cycles}")
        lines.append(f"**Consecutive unwitnessed:** {u.consecutive_unwitnessed}")
        lines.append(f"**Silence flag:** {'ACTIVE' if u.silence_flag else 'clear'}")
        lines.append("")
        lines.append(f"_Seal: `{ProvenancedHeartbeatVerifier.seal(reading)}`_")
        return "\n".join(lines)
