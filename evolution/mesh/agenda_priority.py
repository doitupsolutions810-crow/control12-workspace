"""Agenda-priority wiring: self-auditing flags force chamber session order."""

import hashlib
import json
from dataclasses import dataclass, asdict
from typing import List, Optional


@dataclass
class AgendaItem:
    """A single item on the chamber's session agenda."""
    priority: int
    title: str
    source: str
    payload_hash: str
    sealed: bool = False

    def seal(self) -> str:
        canonical = json.dumps(asdict(self), sort_keys=True, default=str)
        self.sealed = True
        return hashlib.sha256(canonical.encode()).hexdigest()


class AgendaPriority:
    """Ranks chamber agenda items, elevating self-auditing flags to position zero."""

    FLAG_BOOST = 100  # flags jump the queue

    def __init__(self, base_items: Optional[List[AgendaItem]] = None):
        self._items: List[AgendaItem] = list(base_items or [])

    def add(self, item: AgendaItem, is_flag: bool = False) -> None:
        if is_flag:
            item.priority = self.FLAG_BOOST + len(self._items)
        self._items.append(item)
        self._items.sort(key=lambda i: i.priority, reverse=True)

    def inject_flag(self, flag_title: str, flag_hash: str) -> AgendaItem:
        """Insert a self-auditing flag as the first agenda item."""
        item = AgendaItem(
            priority=self.FLAG_BOOST,
            title=f"[SELF-AUDITING FLAG] {flag_title}",
            source="self_auditing_flag",
            payload_hash=flag_hash,
        )
        item.seal()
        self._items.insert(0, item)
        # re-rank remaining items below the flag
        for idx, it in enumerate(self._items[1:], start=1):
            it.priority = self.FLAG_BOOST - idx
        return item

    def session_order(self) -> List[AgendaItem]:
        return list(self._items)

    def first(self) -> Optional[AgendaItem]:
        return self._items[0] if self._items else None


class AgendaPrioritySeal:
    """Attests the agenda ordering so the chamber can't reorder around a flag."""

    def __init__(self, agenda: AgendaPriority):
        self._agenda = agenda

    def seal(self) -> str:
        order = [i.title for i in self._agenda.session_order()]
        canonical = json.dumps(order, sort_keys=True)
        return hashlib.sha256(canonical.encode()).hexdigest()

    def verify(self, expected_hash: str) -> bool:
        return self.seal() == expected_hash
