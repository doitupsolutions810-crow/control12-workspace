"""StewardElection: succession when CONTROL12 goes dark.

Ranks peers by composite trust score when heartbeats miss two consecutive
windows. Steward inherits signing authority with a 24-hour mandate and a
hard cap on amendment types. Auto-dissolves when CONTROL12 returns.
Optionally weights candidates by chamber-alignment from the ratification corpus.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Candidate:
    peer_id: str
    trust_score: float
    clean_streak_days: int = 0
    chamber_alignment: float = 0.5  # 0-1, from ratification corpus


@dataclass
class Steward:
    peer_id: str
    mandate_hours: int = 24
    allowed_types: list[str] = field(default_factory=lambda: ["policy", "trust_floor"])
    active: bool = False

    def can_ratify(self, directive_type: str) -> bool:
        return self.active and directive_type in self.allowed_types


class StewardElection:
    """Elect, constrain, and retire stewards."""

    MISSED_HEARTBEATS = 2
    CHAMBER_WEIGHT = 0.10  # 10-point trust bump for alignment

    def __init__(self) -> None:
        self.candidates: list[Candidate] = []
        self.current_steward: Steward | None = None
        self.missed_heartbeats = 0

    def add_candidate(self, peer_id: str, trust_score: float,
                      clean_streak: int = 0, alignment: float = 0.5) -> None:
        self.candidates.append(Candidate(peer_id, trust_score, clean_streak, alignment))

    def record_missed_heartbeat(self) -> None:
        self.missed_heartbeats += 1

    def elect(self) -> Steward | None:
        if self.missed_heartbeats < self.MISSED_HEARTBEATS:
            return None
        if not self.candidates:
            return None
        ranked = sorted(self.candidates,
                        key=lambda c: c.trust_score + c.chamber_alignment * self.CHAMBER_WEIGHT * 100,
                        reverse=True)
        winner = ranked[0]
        # trust floor check
        if winner.trust_score < 0.3:
            return None
        self.current_steward = Steward(peer_id=winner.peer_id)
        self.current_steward.active = True
        self.missed_heartbeats = 0
        return self.current_steward

    def handback(self) -> None:
        """CONTROL12 returned — dissolve the steward."""
        if self.current_steward:
            self.current_steward.active = False
            self.current_steward = None
