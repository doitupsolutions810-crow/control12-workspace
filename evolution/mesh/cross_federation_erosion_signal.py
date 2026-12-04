"""Cross-federation erosion signal for the Control12 mesh.

Reads clearance index readings from allied federations and detects when
multiple meshes show rising existential breach rates in parallel — a
systemic pattern no single federation's local data would reveal.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class FederationErosionInput:
    """One allied federation's clearance index contribution."""
    federation_id: str
    existential_breach_rate: float
    systemic_breach_rate: float
    near_miss_pressure: float
    index_hash: str

    def __post_init__(self) -> None:
        if not self.federation_id:
            raise ValueError("federation_id must be non-empty")
        for attr in ("existential_breach_rate", "systemic_breach_rate", "near_miss_pressure"):
            val = getattr(self, attr)
            if not 0.0 <= val <= 1.0:
                raise ValueError(f"{attr} must be in [0, 1], got {val}")
        if not self.index_hash:
            raise ValueError("index_hash must be non-empty")


@dataclass(frozen=True)
class ErosionSignal:
    """A detected systemic erosion pattern across allied federations."""
    signal_id: str
    participating_federations: tuple[str, ...]
    mean_existential_breach_rate: float
    max_existential_breach_rate: float
    systemic_breach_rate: float
    parallel_breach_count: int
    severity: str
    reading_hash: str


class CrossFederationErosionSignal:
    """Aggregates allied clearance indexes into a systemic erosion signal."""

    PARALLEL_THRESHOLD = 0.3  # existential breach rate triggering parallel detection
    MIN_FEDERATIONS = 2

    def __init__(self, inputs: list[FederationErosionInput]) -> None:
        if len(inputs) < self.MIN_FEDERATIONS:
            raise ValueError(
                f"at least {self.MIN_FEDERATIONS} federations required, got {len(inputs)}"
            )
        seen: set[str] = set()
        for inp in inputs:
            key = inp.federation_id
            if key in seen:
                raise ValueError(f"duplicate federation_id: {key}")
            seen.add(key)
        self._inputs = tuple(inputs)

    def evaluate(self) -> ErosionSignal | None:
        parallel = [i for i in self._inputs if i.existential_breach_rate >= self.PARALLEL_THRESHOLD]
        if len(parallel) < self.MIN_FEDERATIONS:
            return None
        rates = [i.existential_breach_rate for i in parallel]
        systemic = sum(i.systemic_breach_rate for i in parallel) / len(parallel)
        severity = self._severity(max(rates), systemic)
        signal_id = "erosion-" + hashlib.sha256(
            "".join(sorted(i.federation_id for i in parallel)).encode()
        ).hexdigest()[:12]
        reading_hash = self._hash_reading(parallel, rates, systemic, severity)
        return ErosionSignal(
            signal_id=signal_id,
            participating_federations=tuple(i.federation_id for i in parallel),
            mean_existential_breach_rate=sum(rates) / len(rates),
            max_existential_breach_rate=max(rates),
            systemic_breach_rate=systemic,
            parallel_breach_count=len(parallel),
            severity=severity,
            reading_hash=reading_hash,
        )

    @staticmethod
    def _severity(max_rate: float, systemic: float) -> str:
        combined = (max_rate + systemic) / 2
        if combined >= 0.7:
            return "critical"
        if combined >= 0.45:
            return "elevated"
        return "watch"

    @staticmethod
    def _hash_reading(
        parallel: list[FederationErosionInput],
        rates: list[float],
        systemic: float,
        severity: str,
    ) -> str:
        payload = {
            "federations": sorted(i.federation_id for i in parallel),
            "rates": sorted(rates),
            "systemic": round(systemic, 6),
            "severity": severity,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class ErosionSignalVerifier:
    """Recomputes an erosion signal hash from its bound fields."""

    @staticmethod
    def verify(signal: ErosionSignal, inputs: list[FederationErosionInput]) -> bool:
        parallel = [i for i in inputs if i.existential_breach_rate >= CrossFederationErosionSignal.PARALLEL_THRESHOLD]
        if len(parallel) < CrossFederationErosionSignal.MIN_FEDERATIONS:
            return False
        rates = [i.existential_breach_rate for i in parallel]
        systemic = sum(i.systemic_breach_rate for i in parallel) / len(parallel)
        severity = CrossFederationErosionSignal._severity(max(rates), systemic)
        expected = CrossFederationErosionSignal._hash_reading(parallel, rates, systemic, severity)
        return expected == signal.reading_hash


class ErosionSignalMarkdownRenderer:
    """Zero-JavaScript markdown renderer for the audit page."""

    @staticmethod
    def render(signal: ErosionSignal | None) -> str:
        if signal is None:
            return "# Cross-Federation Erosion Signal\n\n_No parallel breach pattern detected._\n"
        lines = [
            "# Cross-Federation Erosion Signal",
            "",
            f"**Signal ID:** `{signal.signal_id}`",
            f"**Severity:** {signal.severity}",
            f"**Parallel breaches:** {signal.parallel_breach_count}",
            f"**Mean existential breach rate:** {signal.mean_existential_breach_rate:.3f}",
            f"**Max existential breach rate:** {signal.max_existential_breach_rate:.3f}",
            f"**Systemic breach rate:** {signal.systemic_breach_rate:.3f}",
            "",
            "## Participating Federations",
            "",
        ]
        for fid in signal.participating_federations:
            lines.append(f"- `{fid}`")
        lines.append("")
        lines.append(f"**Reading hash:** `{signal.reading_hash[:16]}...`")
        return "\n".join(lines)
