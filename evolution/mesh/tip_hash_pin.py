"""Seal-chain tip-hash pin for the minimal-adoption handshake.

A joining node receives an optional tip hash from the bootstrap's trusted
source, verifies it against the current genome tip on the remote, and
refuses to boot on mismatch. The genesis chapter, replay ceremony, and
composite-receipt citizenship all route through this single canonical ref.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Optional


class TipHashPinError(Exception):
    """Raised when the tip-hash pin fails verification."""


@dataclass
class TipHashPin:
    """Pins a joining node to the federation's canonical seal-chain tip."""

    provided_tip_hash: Optional[str]
    remote_genome_tip_hash: str
    bootstrap_source: str
    node_id: str

    def __post_init__(self) -> None:
        if not self.remote_genome_tip_hash:
            raise ValueError("remote_genome_tip_hash must be non-empty")
        if not self.bootstrap_source:
            raise ValueError("bootstrap_source must be non-empty")
        if not self.node_id:
            raise ValueError("node_id must be non-empty")

    @property
    def pin_active(self) -> bool:
        return self.provided_tip_hash is not None

    def verify(self) -> bool:
        """Return True if the pin holds or no pin was provided."""
        if not self.pin_active:
            return True
        return self.provided_tip_hash == self.remote_genome_tip_hash

    def boot_decision(self) -> str:
        """Decide whether the node may boot."""
        if self.verify():
            return "boot_allowed"
        return "boot_refused"


@dataclass
class TipHashPinRecord:
    """Sealed record of a tip-hash pin attempt."""

    node_id: str
    provided_tip_hash: Optional[str]
    remote_genome_tip_hash: str
    bootstrap_source: str
    decision: str
    pin_hash: str = field(init=False)

    def __post_init__(self) -> None:
        self.pin_hash = self._compute_hash()

    def _compute_hash(self) -> str:
        payload = {
            "node_id": self.node_id,
            "provided_tip_hash": self.provided_tip_hash,
            "remote_genome_tip_hash": self.remote_genome_tip_hash,
            "bootstrap_source": self.bootstrap_source,
            "decision": self.decision,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def to_dict(self) -> dict:
        return {
            "node_id": self.node_id,
            "provided_tip_hash": self.provided_tip_hash,
            "remote_genome_tip_hash": self.remote_genome_tip_hash,
            "bootstrap_source": self.bootstrap_source,
            "decision": self.decision,
            "pin_hash": self.pin_hash,
        }

    @property
    def is_valid(self) -> bool:
        return self.pin_hash == self._compute_hash()


class TipHashPinVerifier:
    """Verifies sealed tip-hash pin records."""

    @staticmethod
    def verify_record(record: TipHashPinRecord) -> bool:
        return record.is_valid


class MinimalAdoptionHandshake:
    """Handshake that routes all downstream adoption through the tip-hash pin."""

    def __init__(self, remote_genome_tip_hash: str, bootstrap_source: str):
        self.remote_genome_tip_hash = remote_genome_tip_hash
        self.bootstrap_source = bootstrap_source

    def attempt(self, node_id: str, provided_tip_hash: Optional[str] = None) -> TipHashPinRecord:
        pin = TipHashPin(
            provided_tip_hash=provided_tip_hash,
            remote_genome_tip_hash=self.remote_genome_tip_hash,
            bootstrap_source=self.bootstrap_source,
            node_id=node_id,
        )
        decision = pin.boot_decision()
        return TipHashPinRecord(
            node_id=node_id,
            provided_tip_hash=provided_tip_hash,
            remote_genome_tip_hash=self.remote_genome_tip_hash,
            bootstrap_source=self.bootstrap_source,
            decision=decision,
        )
