"""RouteMemory: the mesh remembers how its roads feel.

Logs every seal delivery with hop sequence, latency, and outcome.
Computes rolling success rate and median latency per corridor with a
seven-day half-life decay. The path selector reads these stats first.
"""
from __future__ import annotations

import statistics
import time
from dataclasses import dataclass, field


@dataclass
class DeliveryRecord:
    corridor: tuple  # (from_peer, to_peer)
    latency_ms: float
    outcome: str  # delivered, delayed, dropped
    timestamp: float


@dataclass
class CorridorStats:
    corridor: tuple
    records: list[DeliveryRecord] = field(default_factory=list)
    HALF_LIFE_DAYS = 7

    def _decay_weight(self, rec: DeliveryRecord, now: float) -> float:
        age_days = (now - rec.timestamp) / 86400
        return 0.5 ** (age_days / self.HALF_LIFE_DAYS)

    def success_rate(self, now: float | None = None) -> float:
        now = now if now is not None else time.time()
        if not self.records:
            return 0.0
        weighted_ok = sum(self._decay_weight(r, now) for r in self.records
                          if r.outcome == "delivered")
        weighted_total = sum(self._decay_weight(r, now) for r in self.records)
        return weighted_ok / weighted_total if weighted_total else 0.0

    def median_latency(self) -> float:
        latencies = [r.latency_ms for r in self.records if r.outcome != "dropped"]
        return statistics.median(latencies) if latencies else float("inf")

    def sample_count(self) -> int:
        return len(self.records)


class RouteMemory:
    """Corridor delivery memory with decay."""

    STALE_HOURS = 6

    def __init__(self) -> None:
        self.corridors: dict[tuple, CorridorStats] = []

    def record_delivery(self, frm: str, to: str, latency_ms: float,
                        outcome: str) -> None:
        key = (frm, to)
        if key not in self.corridors:
            self.corridors[key] = CorridorStats(corridor=key)
        self.corridors[key].records.append(
            DeliveryRecord(corridor=key, latency_ms=latency_ms,
                           outcome=outcome, timestamp=time.time()))

    def get_stats(self, frm: str, to: str) -> CorridorStats | None:
        return self.corridors.get((frm, to))

    def is_stale(self, frm: str, to: str, now: float | None = None) -> bool:
        stats = self.get_stats(frm, to)
        if stats is None or stats.sample_count() < 3:
            return True
        now = now if now is not None else time.time()
        newest = max(r.timestamp for r in stats.records)
        return (now - newest) > (self.STALE_HOURS * 3600)
