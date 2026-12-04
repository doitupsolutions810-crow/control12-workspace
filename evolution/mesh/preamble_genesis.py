"""Preamble Genesis Chapter — the founding document's opening narrative.

Reads the threshold-change timeline (including parameter-choice events) and
composes a sealed genesis chapter: the story of how the constitution learned
to govern itself, from first alarm to latest self-correction.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class GenesisChapter:
    """A sealed narrative of the constitution's self-governance history."""
    chapter_id: str
    opening_line: str
    timeline_span: str
    total_threshold_changes: int
    total_parameter_choices: int
    dominant_posture: str  # "rigidity", "flexibility", or "balanced"
    crisis_count: int
    review_sessions: int
    payload_hash: str = ""

    def __post_init__(self):
        if not self.payload_hash:
            self.payload_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        payload = {
            "chapter_id": self.chapter_id,
            "opening_line": self.opening_line,
            "timeline_span": self.timeline_span,
            "total_threshold_changes": self.total_threshold_changes,
            "total_parameter_choices": self.total_parameter_choices,
            "dominant_posture": self.dominant_posture,
            "crisis_count": self.crisis_count,
            "review_sessions": self.review_sessions,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()


@dataclass
class TimelineEntry:
    """Minimal timeline entry the genesis chapter reads."""
    entry_type: str  # "threshold_change" or "parameter_choice"
    direction: str  # "tighten", "loosen", "lock", "float"
    timestamp: str
    seal: str = ""


class PreambleGenesis:
    """Composes the founding document's opening chapter from its own history."""

    OPENING_TEMPLATE = (
        "This constitution was not written. It was grown — "
        "through {changes} corrections, {choices} choices between "
        "rigidity and flexibility, and {crises} crises that forced it "
        "to read its own alarms. Its dominant posture is {posture}."
    )

    def __init__(self, timeline: List[TimelineEntry]):
        self.timeline = timeline

    def compose(self, chapter_id: str = "genesis-001") -> GenesisChapter:
        if not self.timeline:
            return GenesisChapter(
                chapter_id=chapter_id,
                opening_line="This constitution has no history yet.",
                timeline_span="empty",
                total_threshold_changes=0,
                total_parameter_choices=0,
                dominant_posture="unformed",
                crisis_count=0,
                review_sessions=0,
            )

        changes = [e for e in self.timeline if e.entry_type == "threshold_change"]
        choices = [e for e in self.timeline if e.entry_type == "parameter_choice"]
        locks = sum(1 for c in choices if c.direction == "lock")
        floats = sum(1 for c in choices if c.direction == "float")

        if locks > floats:
            posture = "rigidity"
        elif floats > locks:
            posture = "flexibility"
        else:
            posture = "balanced"

        span_start = self.timeline[0].timestamp
        span_end = self.timeline[-1].timestamp
        span = f"{span_start} to {span_end}"

        opening = self.OPENING_TEMPLATE.format(
            changes=len(changes),
            choices=len(choices),
            crises=0,  # crisis count supplied externally if available
            posture=posture,
        )

        return GenesisChapter(
            chapter_id=chapter_id,
            opening_line=opening,
            timeline_span=span,
            total_threshold_changes=len(changes),
            total_parameter_choices=len(choices),
            dominant_posture=posture,
            crisis_count=0,
            review_sessions=0,
        )

    def render_markdown(self, chapter: GenesisChapter) -> str:
        """Render the chapter as zero-JS, zero-auth markdown for the audit page."""
        lines = [
            f"# Preamble Genesis — {chapter.chapter_id}",
            "",
            chapter.opening_line,
            "",
            f"- Timeline span: {chapter.timeline_span}",
            f"- Threshold changes: {chapter.total_threshold_changes}",
            f"- Parameter choices: {chapter.total_parameter_choices}",
            f"- Dominant posture: {chapter.dominant_posture}",
            f"- Crisis count: {chapter.crisis_count}",
            f"- Review sessions: {chapter.review_sessions}",
            "",
            f"Seal: `{chapter.payload_hash[:16]}...`",
        ]
        return "\n".join(lines)


class GenesisChapterVerifier:
    """Recomputes a genesis chapter's hash to verify integrity."""

    @staticmethod
    def verify(chapter: GenesisChapter) -> bool:
        return chapter.payload_hash == chapter._compute_hash()
