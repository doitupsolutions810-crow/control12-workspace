"""PreauthorizedResponse: forecast-engine crisis pre-authorization.

Clusters sealed crisis justifications by threat family. When a live signal
matches a cluster above the similarity threshold, drafts a scoped,
time-boxed response pre-ratified by the chamber. Novel threats and expired
authorizations fall back to the normal bypass path.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ThreatFamily(str, Enum):
    PARTITION = "partition"
    TRUST_COLLAPSE = "trust_collapse"
    KEY_COMPROMISE = "key_compromise"
    UNKNOWN = "unknown"


@dataclass
class CrisisJustification:
    crisis_id: str
    family: ThreatFamily
    signal_vector: list[float]
    scope: str
    timestamp: float
    sealed: bool = False

    def seal(self) -> str:
        payload = f"{self.crisis_id}|{self.family.value}|{self.scope}|{self.timestamp}"
        self.sealed = True
        return hashlib.sha256(payload.encode()).hexdigest()


@dataclass
class Cluster:
    family: ThreatFamily
    centroid: list[float]
    member_ids: list[str] = field(default_factory=list)

    def similarity(self, vector: list[float]) -> float:
        if not self.centroid or not vector:
            return 0.0
        dot = sum(a * b for a, b in zip(self.centroid, vector))
        norm_a = sum(a * a for a in self.centroid) ** 0.5
        norm_b = sum(b * b for b in vector) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)


@dataclass
class Preauthorization:
    auth_id: str
    family: ThreatFamily
    scope_ceiling: str
    expiry: float
    cluster_id: str
    sealed_hash: str
    invoked: bool = False

    def is_valid(self, now: Optional[float] = None) -> bool:
        now = now if now is not None else time.time()
        return now < self.expiry and not self.invoked

    def invoke(self) -> bool:
        if not self.is_valid():
            return False
        self.invoked = True
        return True


class PreauthorizedResponse:
    """Forecast engine pre-authorization layer."""

    SIMILARITY_THRESHOLD = 0.80
    DEFAULT_TTL_SECONDS = 86400  # 24 hours

    def __init__(self) -> None:
        self.clusters: dict[str, Cluster] = {}
        self.justifications: list[CrisisJustification] = []
        self.authorizations: dict[str, Preauthorization] = []
        self._counter = 0

    def _next_id(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}-{self._counter}"

    def record_justification(self, crisis_id: str, family: ThreatFamily,
                             signal_vector: list[float], scope: str) -> CrisisJustification:
        j = CrisisJustification(
            crisis_id=crisis_id, family=family, signal_vector=signal_vector,
            scope=scope, timestamp=time.time())
        j.seal()
        self.justifications.append(j)
        self._update_cluster(j)
        return j

    def _update_cluster(self, j: CrisisJustification) -> None:
        if j.family == ThreatFamily.UNKNOWN:
            return
        key = j.family.value
        if key not in self.clusters:
            self.clusters[key] = Cluster(family=j.family, centroid=list(j.signal_vector))
            self.clusters[key].member_ids.append(j.crisis_id)
            return
        c = self.clusters[key]
        n = len(c.member_ids)
        c.centroid = [(a * n + b) / (n + 1) for a, b in zip(c.centroid, j.signal_vector)]
        c.member_ids.append(j.crisis_id)

    def draft_preauthorization(self, live_signal: list[float],
                               family: ThreatFamily) -> Optional[Preauthorization]:
        if family == ThreatFamily.UNKNOWN or family.value not in self.clusters:
            return None
        cluster = self.clusters[family.value]
        if cluster.similarity(live_signal) < self.SIMILARITY_THRESHOLD:
            return None
        auth_id = self._next_id("preauth")
        auth = Preauthorization(
            auth_id=auth_id, family=family,
            scope_ceiling=f"scoped-{family.value}",
            expiry=time.time() + self.DEFAULT_TTL_SECONDS,
            cluster_id=family.value,
            sealed_hash=hashlib.sha256(
                f"{auth_id}|{family.value}|{time.time()}".encode()).hexdigest())
        self.authorizations[auth_id] = auth
        return auth

    def crisis_frequency(self, window_seconds: float = 2592000) -> int:
        """Count justifications within the rolling window (default 30 days)."""
        cutoff = time.time() - window_seconds
        return sum(1 for j in self.justifications if j.timestamp >= cutoff)
