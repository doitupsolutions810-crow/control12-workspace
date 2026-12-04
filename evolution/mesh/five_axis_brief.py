"""Five-axis pre-election brief: the four silence axes plus deliberation tempo.

Extends FourAxisBrief with an optional TempoReading from the deliberation-latency
module, sealing mean and max latency plus drag flags into the brief hash.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Sequence, Tuple

from four_axis_brief import (
    BriefSealError,
    FourAxisBrief,
    FourAxisHeartbeat,
    FourAxisBriefComposer,
    FourAxisBriefMarkdownRenderer,
    FourAxisBriefVerifier,
)
from deliberation_latency import DeliberationTempo, TempoReading


def _canon(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class TempoAxisReading:
    """The fifth axis: deliberation tempo across pending amendments."""

    mean_latency_seconds: float
    max_latency_seconds: float
    drag_count: int
    reading_count: int
    axis_seal: str

    def __post_init__(self) -> None:
        if self.mean_latency_seconds < 0:
            raise BriefSealError("mean_latency_seconds must be non-negative")
        if self.max_latency_seconds < 0:
            raise BriefSealError("max_latency_seconds must be non-negative")
        if self.drag_count < 0:
            raise BriefSealError("drag_count must be non-negative")
        if self.reading_count < 0:
            raise BriefSealError("reading_count must be non-negative")
        if self.drag_count > self.reading_count:
            raise BriefSealError("drag_count cannot exceed reading_count")

    def seal_hash(self) -> str:
        return _sha256(_canon(self.__dict__.copy()))

    @property
    def drag_ratio(self) -> float:
        if self.reading_count == 0:
            return 0.0
        return self.drag_count / self.reading_count


@dataclass(frozen=True)
class FiveAxisBrief:
    """Four-axis brief extended with the deliberation-tempo axis."""

    base_brief: FourAxisBrief
    tempo: Optional[TempoAxisReading]
    brief_hash: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "brief_hash", self._compute_hash())

    def _compute_hash(self) -> str:
        payload = {
            "base_brief_hash": self.base_brief.brief_hash,
            "tempo_hash": self.tempo.seal_hash() if self.tempo else None,
        }
        return _sha256(_canon(payload))

    def verify(self) -> bool:
        return self.brief_hash == self._compute_hash()


class FiveAxisBriefComposer:
    """Composes a FiveAxisBrief from a FourAxisBrief and tempo readings."""

    def __init__(
        self,
        base_brief: FourAxisBrief,
        tempo_readings: Optional[Sequence[TempoReading]] = None,
    ) -> None:
        self._base = base_brief
        self._readings = list(tempo_readings) if tempo_readings else []

    def compose(self) -> FiveAxisBrief:
        tempo_axis = None
        if self._readings:
            latencies = [r.latency_seconds for r in self._readings]
            drag_count = sum(1 for r in self._readings if DeliberationTempo.is_drag(r))
            tempo_axis = TempoAxisReading(
                mean_latency_seconds=sum(latencies) / len(latencies),
                max_latency_seconds=max(latencies),
                drag_count=drag_count,
                reading_count=len(self._readings),
                axis_seal=DeliberationTempo.axis_seal(self._readings),
            )
        return FiveAxisBrief(base_brief=self._base, tempo=tempo_axis)


class FiveAxisBriefVerifier:
    """Verifies a FiveAxisBrief seal independently."""

    @staticmethod
    def verify(brief: FiveAxisBrief) -> bool:
        return brief.verify()

    @staticmethod
    def verify_matches_base(brief: FiveAxisBrief, base: FourAxisBrief) -> bool:
        return brief.base_brief.brief_hash == base.brief_hash


class FiveAxisBriefMarkdownRenderer:
    """Zero-JavaScript markdown with a Deliberation Tempo section."""

    @staticmethod
    def render(brief: FiveAxisBrief) -> str:
        base_md = FourAxisBriefMarkdownRenderer.render(brief.base_brief)
        lines = base_md.split("\n")
        insert_at = len(lines) - 1
        if brief.tempo is None:
            section = [
                "",
                "## Deliberation Tempo (Fifth Axis)",
                "- No tempo readings available",
            ]
        else:
            section = [
                "",
                "## Deliberation Tempo (Fifth Axis)",
                f"- Mean latency: {brief.tempo.mean_latency_seconds:.0f}s",
                f"- Max latency: {brief.tempo.max_latency_seconds:.0f}s",
                f"- Drag count: {brief.tempo.drag_count} of {brief.tempo.reading_count}",
                f"- Drag ratio: {brief.tempo.drag_ratio:.2f}",
                f"- Axis seal: {brief.tempo.axis_seal[:16]}...",
            ]
        lines[insert_at:insert_at] = section
        lines.append(f"Five-axis brief hash: {brief.brief_hash}")
        return "\n".join(lines)
