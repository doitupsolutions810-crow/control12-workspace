from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime

from evolution.mesh.governance_node import PreambleAmendment, RatificationReading


@dataclass(frozen=True)
class TempoReading:
    amendment_hash: str
    proposed_at: str
    sealed_at: str
    latency_seconds: float

    @property
    def tempo_hash(self) -> str:
        payload = {
            "amendment_hash": self.amendment_hash,
            "proposed_at": self.proposed_at,
            "sealed_at": self.sealed_at,
            "latency_seconds": self.latency_seconds,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class DeliberationTempo:
    """Fifth-axis heartbeat: measures deliberation latency per amendment."""

    DRAG_THRESHOLD_SECONDS = 72 * 3600  # 72 hours

    @staticmethod
    def measure(
        amendment: PreambleAmendment,
        reading: RatificationReading,
    ) -> TempoReading:
        t0 = datetime.fromisoformat(amendment.proposed_at.replace("Z", "+00:00"))
        t1 = datetime.fromisoformat(reading.sealed_at.replace("Z", "+00:00"))
        delta = (t1 - t0).total_seconds()
        if delta < 0:
            raise ValueError("sealed_at precedes proposed_at")
        return TempoReading(
            amendment_hash=amendment.amendment_hash,
            proposed_at=amendment.proposed_at,
            sealed_at=reading.sealed_at,
            latency_seconds=delta,
        )

    @staticmethod
    def is_drag(tempo: TempoReading) -> bool:
        return tempo.latency_seconds > DeliberationTempo.DRAG_THRESHOLD_SECONDS

    @staticmethod
    def axis_seal(readings: list[TempoReading]) -> str:
        seals = sorted(r.tempo_hash for r in readings)
        canonical = json.dumps(seals, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()
