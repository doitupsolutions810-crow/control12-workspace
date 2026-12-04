"""Behavioral interdiction extension for cross-federation revocation propagation.

Extends the majority-attestation machinery from credential revocations to
behavioral interdictions: a mesh that betrays the shared witness can be
interdicted from all bridges pending chamber review, with the same
cross-signing quorum and dissent-recording pattern.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Sequence, Set, Tuple


class InterdictionReason(Enum):
    BETRAYED_SHARED_WITNESS = "betrayed_shared_witness"
    FORGED_ATTESTATION = "forged_attestation"
    TAMPERED_SEAL_CHAIN = "tampered_seal_chain"
    REPEATED_BRIDGE_ABUSE = "repeated_bridge_abuse"
    CONSENSUS_VIOLATION = "consensus_violation"


class InterdictionStatus(Enum):
    PENDING = "pending"
    ACTIVE = "active"
    LIFTED = "lifted"
    REJECTED = "rejected"


@dataclass(frozen=True)
class InterdictionProposal:
    interdiction_id: str
    target_mesh_id: str
    issuing_federation: str
    reason: InterdictionReason
    evidence_hash: str
    proposed_at: str

    def __post_init__(self) -> None:
        if not self.interdiction_id:
            raise ValueError("interdiction_id must be non-empty")
        if not self.target_mesh_id:
            raise ValueError("target_mesh_id must be non-empty")
        if not self.issuing_federation:
            raise ValueError("issuing_federation must be non-empty")
        if not self.evidence_hash:
            raise ValueError("evidence_hash must be non-empty")
        if not self.proposed_at:
            raise ValueError("proposed_at must be non-empty")

    def payload_hash(self) -> str:
        payload = {
            "interdiction_id": self.interdiction_id,
            "target_mesh_id": self.target_mesh_id,
            "issuing_federation": self.issuing_federation,
            "reason": self.reason.value,
            "evidence_hash": self.evidence_hash,
            "proposed_at": self.proposed_at,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()


@dataclass(frozen=True)
class BridgeAttestation:
    federation_id: str
    signature_hash: str
    attested_at: str

    def __post_init__(self) -> None:
        if not self.federation_id:
            raise ValueError("federation_id must be non-empty")
        if not self.signature_hash:
            raise ValueError("signature_hash must be non-empty")
        if not self.attested_at:
            raise ValueError("attested_at must be non-empty")


@dataclass(frozen=True)
class InterdictionReceipt:
    proposal: InterdictionProposal
    status: InterdictionStatus
    attestations: Tuple[BridgeAttestation, ...]
    dissent_log: Tuple[str, ...]
    receipt_hash: str = field(default="", compare=False)

    def __post_init__(self) -> None:
        if not self.receipt_hash:
            object.__setattr__(self, "receipt_hash", self._compute_hash())

    def _compute_hash(self) -> str:
        payload = {
            "proposal_hash": self.proposal.payload_hash(),
            "status": self.status.value,
            "attestations": sorted(
                (a.federation_id, a.signature_hash, a.attested_at)
                for a in self.attestations
            ),
            "dissent_log": list(self.dissent_log),
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode("utf-8")
        ).hexdigest()

    def to_dict(self) -> dict:
        return {
            "proposal": {
                "interdiction_id": self.proposal.interdiction_id,
                "target_mesh_id": self.proposal.target_mesh_id,
                "issuing_federation": self.proposal.issuing_federation,
                "reason": self.proposal.reason.value,
                "evidence_hash": self.proposal.evidence_hash,
                "proposed_at": self.proposal.proposed_at,
                "payload_hash": self.proposal.payload_hash(),
            },
            "status": self.status.value,
            "attestations": [
                {
                    "federation_id": a.federation_id,
                    "signature_hash": a.signature_hash,
                    "attested_at": a.attested_at,
                }
                for a in self.attestations
            ],
            "dissent_log": list(self.dissent_log),
            "receipt_hash": self.receipt_hash,
        }


class InterdictionGate:
    """Majority-attestation gate for behavioral interdictions."""

    def __init__(
        self,
        proposal: InterdictionProposal,
        ratified_federations: Sequence[str],
    ) -> None:
        if not ratified_federations:
            raise ValueError("ratified_federations must be non-empty")
        seen: Set[str] = set()
        for fed in ratified_federations:
            if fed in seen:
                raise ValueError(f"duplicate federation: {fed}")
            seen.add(fed)
        self.proposal = proposal
        self.ratified_federations = tuple(ratified_federations)
        self._quorum = len(ratified_federations) // 2 + 1

    def evaluate(
        self,
        attestations: Sequence[BridgeAttestation],
        dissent_log: Sequence[str] = tuple(),
    ) -> InterdictionReceipt:
        attester_ids = {a.federation_id for a in attestations}
        unknown = attester_ids - set(self.ratified_federations)
        if unknown:
            raise ValueError(f"attestations from non-ratified federations: {unknown}")
        dup_check: Set[str] = set()
        for a in attestations:
            if a.federation_id in dup_check:
                raise ValueError(f"duplicate attestation from {a.federation_id}")
            dup_check.add(a.federation_id)

        if len(attestations) >= self._quorum:
            status = InterdictionStatus.ACTIVE
        else:
            status = InterdictionStatus.PENDING

        return InterdictionReceipt(
            proposal=self.proposal,
            status=status,
            attestations=tuple(attestations),
            dissent_log=tuple(dissent_log),
        )


class InterdictionGateVerifier:
    """Recomputes receipt hashes independently."""

    @staticmethod
    def verify(receipt: InterdictionReceipt) -> bool:
        return receipt.receipt_hash == receipt._compute_hash()


class InterdictionMarkdownRenderer:
    """Zero-JavaScript markdown rendering for interdiction receipts."""

    @staticmethod
    def render(receipt: InterdictionReceipt) -> str:
        lines = [
            f"# Interdiction Receipt: {receipt.proposal.interdiction_id}",
            "",
            f"- Target mesh: {receipt.proposal.target_mesh_id}",
            f"- Issuing federation: {receipt.proposal.issuing_federation}",
            f"- Reason: {receipt.proposal.reason.value}",
            f"- Status: {receipt.status.value}",
            f"- Evidence hash: {receipt.proposal.evidence_hash}",
            f"- Attestations: {len(receipt.attestations)}",
            f"- Receipt hash: {receipt.receipt_hash[:16]}...",
        ]
        if receipt.dissent_log:
            lines.append("")
            lines.append("## Dissent")
            for d in receipt.dissent_log:
                lines.append(f"- {d}")
        return "\n".join(lines)
