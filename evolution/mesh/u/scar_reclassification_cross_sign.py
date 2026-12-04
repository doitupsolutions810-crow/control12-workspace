"""ScarReclassificationCrossSign — federated cross-sign required before scar status flips."""
import hashlib
from dataclasses import dataclass, field
from typing import List, Dict, Any, Set


@dataclass
class CrossSignReceipt:
    scar_id: str
    old_classification: str
    new_classification: str
    proposer: str
    attestations: List[str] = field(default_factory=list)
    dissent: List[str] = field(default_factory=list)
    receipt_seal: str = ""

    def compute_seal(self) -> str:
        payload = (f"{self.scar_id}|{self.old_classification}|{self.new_classification}"
                   f"|{self.proposer}|{','.join(sorted(self.attestations))}"
                   f"|{','.join(sorted(self.dissent))}")
        return hashlib.sha256(payload.encode()).hexdigest()

    def seal_receipt(self) -> None:
        self.receipt_seal = self.compute_seal()

    def verify(self) -> bool:
        return self.receipt_seal == self.compute_seal()


@dataclass
class ScarReclassificationCrossSign:
    ratified_bridges: Set[str] = field(default_factory=set)
    receipts: List[CrossSignReceipt] = field(default_factory=list)

    def propose_reclassification(self, scar_id: str, old_classification: str,
                                 new_classification: str, proposer: str) -> CrossSignReceipt:
        receipt = CrossSignReceipt(scar_id, old_classification, new_classification, proposer)
        return receipt

    def attest(self, receipt: CrossSignReceipt, bridge: str) -> bool:
        if bridge not in self.ratified_bridges:
            return False
        if bridge not in receipt.attestations:
            receipt.attestations.append(bridge)
        return True

    def record_dissent(self, receipt: CrossSignReceipt, bridge: str) -> None:
        if bridge not in receipt.dissent:
            receipt.dissent.append(bridge)

    def try_commit(self, receipt: CrossSignReceipt) -> bool:
        majority = len(self.ratified_bridges) / 2
        if len(receipt.attestations) > majority:
            receipt.seal_receipt()
            self.receipts.append(receipt)
            return True
        return False

    def verify_all(self) -> bool:
        return all(r.verify() for r in self.receipts)
