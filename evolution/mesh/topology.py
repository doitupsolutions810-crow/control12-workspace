"""Topology: the mesh's physical layout as learned reliability.

Soft-weights peer connections from repair-log frequency. Demoted peers
drift to the periphery; clean-history peers earn hub bonuses and shortcut
routes. No hard cuts — every peer remains reachable.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Peer:
    peer_id: str
    route_weight: float = 1.0
    has_shortcut: bool = False
    partition_count: int = 0
    clean_days: int = 0


class RewireRule:
    """Scores connection priority from repair history."""

    DEMOTION_FACTOR = 0.5
    PROMOTION_BONUS = 1.5
    SHORTCUT_CLEAN_DAYS = 30

    def __init__(self) -> None:
        self.peers: dict[str, Peer] = {}

    def add_peer(self, peer_id: str) -> None:
        self.peers[peer_id] = Peer(peer_id=peer_id)

    def record_partition(self, peer_id: str) -> None:
        p = self.peers[peer_id]
        p.partition_count += 1
        p.route_weight *= self.DEMOTION_FACTOR

    def record_clean_day(self, peer_id: str) -> None:
        p = self.peers[peer_id]
        p.clean_days += 1
        if p.clean_days >= self.SHORTCUT_CLEAN_DAYS and not p.has_shortcut:
            p.has_shortcut = True
            p.route_weight *= self.PROMOTION_BONUS

    def connection_priority(self, peer_id: str) -> float:
        return self.peers[peer_id].route_weight
