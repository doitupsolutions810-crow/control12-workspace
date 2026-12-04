"""RepairHistory: the mesh's memory of its own scars.

Appends every quarantine, splice, and rejoin to a JSONL log keyed by peer
subgroup. On boot, pre-loads suspicion flags that tighten partition
thresholds for repeat offenders. Suspicion clears after 30 clean days.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class RepairEvent:
    subgroup: str
    event_type: str  # quarantine, splice, rejoin
    divergence: float
    timestamp: float
    sealed: bool = False


class RepairHistory:
    """Persistent repair log with suspicion tracking."""

    SUSPICION_THRESHOLD = 3  # partitions in 7 days
    CLEAN_WINDOW_DAYS = 30
    TIGHTENED_THRESHOLD_BLOCKS = 1
    NORMAL_THRESHOLD_BLOCKS = 2

    def __init__(self, log_path: str = "repair_history.jsonl") -> None:
        self.log_path = Path(log_path)
        self.events: list[RepairEvent] = []
        self.suspicion: dict[str, bool] = {}
        self._load()

    def _load(self) -> None:
        if self.log_path.exists():
            for line in self.log_path.read_text().splitlines():
                if line.strip():
                    data = json.loads(line)
                    self.events.append(RepairEvent(**data))
            self._recompute_suspicion()

    def record(self, subgroup: str, event_type: str, divergence: float) -> RepairEvent:
        e = RepairEvent(subgroup=subgroup, event_type=event_type,
                        divergence=divergence, timestamp=time.time())
        self.events.append(e)
        with self.log_path.open("a") as f:
            f.write(json.dumps(e.__dict__) + "\n")
        self._recompute_suspicion()
        return e

    def _recompute_suspicion(self) -> None:
        now = time.time()
        week_ago = now - 604800
        for subgroup in {e.subgroup for e in self.events}:
            recent_partitions = [e for e in self.events
                                 if e.subgroup == subgroup
                                 and e.event_type == "quarantine"
                                 and e.timestamp >= week_ago]
            self.suspicion[subgroup] = len(recent_partitions) >= self.SUSPICION_THRESHOLD

    def partition_threshold(self, subgroup: str) -> int:
        if self.suspicion.get(subgroup, False):
            return self.TIGHTENED_THRESHOLD_BLOCKS
        return self.NORMAL_THRESHOLD_BLOCKS

    def clear_suspicion(self, subgroup: str) -> None:
        """Clear suspicion after 30 clean days."""
        now = time.time()
        clean_since = now - (self.CLEAN_WINDOW_DAYS * 86400)
        recent = [e for e in self.events
                  if e.subgroup == subgroup and e.timestamp >= clean_since]
        if not recent:
            self.suspicion[subgroup] = False
