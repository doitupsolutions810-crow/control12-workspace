"""Cache-miss signal for the shared applicant registry.

A cold cache miss on a well-traveled applicant is itself a signal worth sealing.
When a ratified mesh queries the shared applicant registry and finds no entry for
an applicant that other federations have evaluated, the absence is recorded as a
CacheMissSignal bound to the querying mesh, the applicant, and the query
timestamp. The signal does not block the query — it flags the gap for the
chamber and feeds the divergence projection as a registry-coverage warning.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import FrozenSet


class CacheMissSignalError(Exception):
    """Raised when a cache-miss signal fails validation."""


@dataclass(frozen=True)
class CacheMissSignal:
    """A sealed record that a registry query returned no entry for an applicant."""

    querying_mesh_id: str
    applicant_id: str
    query_timestamp: str
    registry_hash_at_query: str
    entry_count_at_query: int

    def __post_init__(self) -> None:
        if not self.querying_mesh_id:
            raise CacheMissSignalError("querying_mesh_id must be non-empty")
        if not self.applicant_id:
            raise CacheMissSignalError("applicant_id must be non-empty")
        if not self.query_timestamp:
            raise CacheMissSignalError("query_timestamp must be non-empty")
        if not self.registry_hash_at_query:
            raise CacheMissSignalError("registry_hash_at_query must be non-empty")
        if self.entry_count_at_query < 0:
            raise CacheMissSignalError("entry_count_at_query must be non-negative")

    @property
    def signal_hash(self) -> str:
        payload = json.dumps(
            {
                "querying_mesh_id": self.querying_mesh_id,
                "applicant_id": self.applicant_id,
                "query_timestamp": self.query_timestamp,
                "registry_hash_at_query": self.registry_hash_at_query,
                "entry_count_at_query": self.entry_count_at_query,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def to_dict(self) -> dict:
        return {
            "querying_mesh_id": self.querying_mesh_id,
            "applicant_id": self.applicant_id,
            "query_timestamp": self.query_timestamp,
            "registry_hash_at_query": self.registry_hash_at_query,
            "entry_count_at_query": self.entry_count_at_query,
            "signal_hash": self.signal_hash,
        }


@dataclass(frozen=True)
class CacheMissReading:
    """Aggregated cache-miss readings across querying meshes for one applicant."""

    applicant_id: str
    miss_count: int
    querying_mesh_ids: FrozenSet[str]
    registry_hashes_observed: FrozenSet[str]
    coverage_gap_flag: bool

    @property
    def reading_hash(self) -> str:
        payload = json.dumps(
            {
                "applicant_id": self.applicant_id,
                "miss_count": self.miss_count,
                "querying_mesh_ids": sorted(self.querying_mesh_ids),
                "registry_hashes_observed": sorted(self.registry_hashes_observed),
                "coverage_gap_flag": self.coverage_gap_flag,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()


class CacheMissSignalBuilder:
    """Aggregates CacheMissSignals into a CacheMissReading per applicant."""

    COVERAGE_GAP_THRESHOLD = 2

    def __init__(self) -> None:
        self._signals: list[CacheMissSignal] = []

    def add(self, signal: CacheMissSignal) -> None:
        if signal in self._signals:
            raise CacheMissSignalError(
                f"duplicate cache-miss signal for applicant {signal.applicant_id} "
                f"from mesh {signal.querying_mesh_id}"
            )
        self._signals.append(signal)

    def build_reading(self, applicant_id: str) -> CacheMissReading:
        if not applicant_id:
            raise CacheMissSignalError("applicant_id must be non-empty")
        applicant_signals = [s for s in self._signals if s.applicant_id == applicant_id]
        if not applicant_signals:
            return CacheMissReading(
                applicant_id=applicant_id,
                miss_count=0,
                querying_mesh_ids=frozenset(),
                registry_hashes_observed=frozenset(),
                coverage_gap_flag=False,
            )
        mesh_ids = frozenset(s.querying_mesh_id for s in applicant_signals)
        registry_hashes = frozenset(s.registry_hash_at_query for s in applicant_signals)
        gap_flag = len(mesh_ids) >= self.COVERAGE_GAP_THRESHOLD
        return CacheMissReading(
            applicant_id=applicant_id,
            miss_count=len(applicant_signals),
            querying_mesh_ids=mesh_ids,
            registry_hashes_observed=registry_hashes,
            coverage_gap_flag=gap_flag,
        )


class CacheMissSignalVerifier:
    """Verifies cache-miss signal and reading integrity."""

    @staticmethod
    def verify_signal(signal: CacheMissSignal) -> bool:
        try:
            _ = signal.signal_hash
            return True
        except Exception:
            return False

    @staticmethod
    def verify_reading(reading: CacheMissReading) -> bool:
        try:
            _ = reading.reading_hash
            expected_flag = (
                len(reading.querying_mesh_ids) >= CacheMissSignalBuilder.COVERAGE_GAP_THRESHOLD
            )
            return reading.coverage_gap_flag == expected_flag
        except Exception:
            return False


class CacheMissMarkdownRenderer:
    """Renders cache-miss readings as zero-JavaScript markdown."""

    @staticmethod
    def render(reading: CacheMissReading) -> str:
        if reading.miss_count == 0:
            return (
                f"# Cache-Miss Reading: {reading.applicant_id}\n\n"
                f"No cache misses recorded. Registry coverage is complete "
                f"for this applicant.\n"
            )
        lines = [
            f"# Cache-Miss Reading: {reading.applicant_id}",
            "",
            f"- Miss count: {reading.miss_count}",
            f"- Querying meshes: {len(reading.querying_mesh_ids)}",
            f"- Registry hashes observed: {len(reading.registry_hashes_observed)}",
            f"- Coverage gap flag: {reading.coverage_gap_flag}",
            f"- Reading hash: {reading.reading_hash[:16]}...",
        ]
        if reading.coverage_gap_flag:
            lines.append(
                ""
            )
            lines.append(
                "**WARNING:** Two or more ratified meshes queried this applicant "
                "with no registry entry. The shared index has a coverage gap "
                "worth sealing."
            )
        return "\n".join(lines) + "\n"
