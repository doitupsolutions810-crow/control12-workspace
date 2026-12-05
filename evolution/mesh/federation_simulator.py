from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field


@dataclass
class MeshState:
    mesh_id: str
    silence_count: int = 0
    unwitnessed_cycles: int = 0
    amendment_latencies: list = field(default_factory=list)
    ratification_count: int = 0
    seal_chain: list = field(default_factory=list)

    def feed_silence(self) -> None:
        self.silence_count += 1
        self._seal()

    def feed_unwitnessed(self) -> None:
        self.unwitnessed_cycles += 1
        self._seal()

    def feed_amendment_latency(self, seconds: float) -> None:
        if seconds < 0:
            raise ValueError("latency cannot be negative")
        self.amendment_latencies.append(seconds)
        self._seal()

    def ratify(self) -> None:
        self.ratification_count += 1
        self._seal()

    def _seal(self) -> None:
        payload = {
            "mesh_id": self.mesh_id,
            "silence_count": self.silence_count,
            "unwitnessed_cycles": self.unwitnessed_cycles,
            "latencies": self.amendment_latencies,
            "ratification_count": self.ratification_count,
            "prior": self.seal_chain[-1] if self.seal_chain else None,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        self.seal_chain.append(hashlib.sha256(canonical.encode()).hexdigest())

    @property
    def drag_ratio(self) -> float:
        if not self.amendment_latencies:
            return 0.0
        over = sum(1 for l in self.amendment_latencies if l > 259200)
        return over / len(self.amendment_latencies)

    @property
    def max_latency(self) -> float:
        return max(self.amendment_latencies) if self.amendment_latencies else 0.0

    def verify_chain(self) -> bool:
        if not self.seal_chain:
            return True
        payload = {
            "mesh_id": self.mesh_id,
            "silence_count": self.silence_count,
            "unwitnessed_cycles": self.unwitnessed_cycles,
            "latencies": self.amendment_latencies,
            "ratification_count": self.ratification_count,
            "prior": self.seal_chain[-2] if len(self.seal_chain) > 1 else None,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest() == self.seal_chain[-1]

    def state_hash(self) -> str:
        payload = {
            "mesh_id": self.mesh_id,
            "silence_count": self.silence_count,
            "unwitnessed_cycles": self.unwitnessed_cycles,
            "latencies": self.amendment_latencies,
            "ratification_count": self.ratification_count,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class FederationSimulator:
    def __init__(self):
        self.meshes: dict = {}

    def spawn(self, mesh_id: str) -> MeshState:
        if mesh_id in self.meshes:
            raise ValueError(f"mesh already exists: {mesh_id}")
        state = MeshState(mesh_id=mesh_id)
        self.meshes[mesh_id] = state
        return state

    def round_seal(self) -> str:
        seals = sorted(m.state_hash() for m in self.meshes.values())
        canonical = json.dumps(seals, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def verify_all(self) -> bool:
        return all(m.verify_chain() for m in self.meshes.values())
