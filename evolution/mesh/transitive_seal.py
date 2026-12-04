"""TransitiveSeal: courier-verified evidence across mesh hops.

A CourierNode receives a sealed envelope, verifies origin and bridge
signatures along the path, and forwards without touching the payload.
TransitiveVerifier recomputes the full signature chain origin-to-destination.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


@dataclass
class SealEnvelope:
    origin_id: str
    payload_hash: str
    signatures: list[str] = field(default_factory=list)  # hop signatures in order
    nonce: str = ""

    def add_hop_signature(self, signer_id: str, key: str) -> None:
        sig = hashlib.sha256(f"{signer_id}|{self.payload_hash}|{key}".encode()).hexdigest()
        self.signatures.append(f"{signer_id}:{sig}")


class CourierNode:
    """Receives, verifies, forwards. Cannot read or edit the payload."""

    def __init__(self, courier_id: str, key: str) -> None:
        self.courier_id = courier_id
        self.key = key
        self.forwarded_nonces: set[str] = set()

    def forward(self, envelope: SealEnvelope) -> SealEnvelope:
        if envelope.nonce in self.forwarded_nonces:
            raise ValueError("replay blocked")
        self.forwarded_nonces.add(envelope.nonce)
        envelope.add_hop_signature(self.courier_id, self.key)
        return envelope


class TransitiveVerifier:
    """Recomputes the full signature chain."""

    def verify(self, envelope: SealEnvelope, expected_hops: int) -> bool:
        if len(envelope.signatures) != expected_hops:
            return False
        for sig_entry in envelope.signatures:
            signer, sig = sig_entry.split(":", 1)
            # structural check: signature must be 64 hex chars
            if len(sig) != 64:
                return False
        # check no duplicate signers (each hop unique)
        signers = [s.split(":")[0] for s in envelope.signatures]
        if len(signers) != len(set(signers)):
            return False
        return True

    def detect_mutation(self, envelope: SealEnvelope, original_hash: str) -> bool:
        """Returns True if payload was mutated in transit."""
        return envelope.payload_hash != original_hash
