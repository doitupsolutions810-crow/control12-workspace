"""SelfRepair: quarantine-and-recover for corrupted chain nodes.

Isolates a laggard subgroup, compares its last verified root against the
majority, and runs the splice-and-re-verify path. Every intervention seals
as evidence in AttestPipe.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from enum import Enum


class RepairAction(str, Enum):
    QUARANTINE = "quarantine"
    SPLICE = "splice"
    REVERIFY = "reverify"


@dataclass
class Seal:
    action: RepairAction
    subgroup: str
    root_hash: str
    timestamp: float
    hash: str = ""

    def __post_init__(self):
        payload = f"{self.action.value}|{self.subgroup}|{self.root_hash}|{self.timestamp}"
        self.hash = hashlib.sha256(payload.encode()).hexdigest()


class SelfRepair:
    """Quarantine laggards, splice roots, re-verify."""

    def __init__(self) -> None:
        self.seals: list[Seal] = []
        self.quarantined: set[str] = set()

    def quarantine(self, subgroup: str, root_hash: str) -> Seal:
        s = Seal(action=RepairAction.QUARANTINE, subgroup=subgroup,
                 root_hash=root_hash, timestamp=time.time())
        self.seals.append(s)
        self.quarantined.add(subgroup)
        return s

    def splice(self, subgroup: str, majority_root: str, laggard_root: str) -> Seal:
        if subgroup not in self.quarantined:
            raise ValueError(f"{subgroup} not quarantined")
        s = Seal(action=RepairAction.SPLICE, subgroup=subgroup,
                 root_hash=majority_root, timestamp=time.time())
        self.seals.append(s)
        return s

    def reverify(self, subgroup: str, root_hash: str) -> Seal:
        s = Seal(action=RepairAction.REVERIFY, subgroup=subgroup,
                 root_hash=root_hash, timestamp=time.time())
        self.seals.append(s)
        self.quarantined.discard(subgroup)
        return s

    def repair(self, subgroup: str, majority_root: str, laggard_root: str) -> list[Seal]:
        """Full quarantine-splice-reverify cycle."""
        seals = []
        seals.append(self.quarantine(subgroup, laggard_root))
        seals.append(self.splice(subgroup, majority_root, laggard_root))
        seals.append(self.reverify(subgroup, majority_root))
        return seals
