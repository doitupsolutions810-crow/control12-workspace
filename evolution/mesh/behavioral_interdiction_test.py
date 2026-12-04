"""Twelve-path test suite for behavioral interdiction."""

import hashlib
import json
import unittest

from behavioral_interdiction import (
    BridgeAttestation,
    InterdictionGate,
    InterdictionGateVerifier,
    InterdictionMarkdownRenderer,
    InterdictionProposal,
    InterdictionReason,
    InterdictionReceipt,
    InterdictionStatus,
)


PROPOSAL = InterdictionProposal(
    interdiction_id="int-001",
    target_mesh_id="mesh-zeta",
    issuing_federation="fed-alpha",
    reason=InterdictionReason.BETRAYED_SHARED_WITNESS,
    evidence_hash="e" * 64,
    proposed_at="2026-12-04T21:00:00Z",
)

FEDERATIONS = ("fed-alpha", "fed-beta", "fed-gamma", "fed-delta")


class TestBehavioralInterdiction(unittest.TestCase):
    def _attestation(self, fed: str, salt: str = "") -> BridgeAttestation:
        return BridgeAttestation(
            federation_id=fed,
            signature_hash=hashlib.sha256(f"{fed}{salt}".encode()).hexdigest(),
            attested_at="2026-12-04T21:05:00Z",
        )

    def test_unanimous_activates(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation(f) for f in FEDERATIONS]
        receipt = gate.evaluate(atts)
        self.assertEqual(receipt.status, InterdictionStatus.ACTIVE)
        self.assertEqual(len(receipt.attestations), 4)

    def test_majority_activates(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation(f) for f in FEDERATIONS[:3]]
        receipt = gate.evaluate(atts)
        self.assertEqual(receipt.status, InterdictionStatus.ACTIVE)

    def test_sub_quorum_stays_pending(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation(f) for f in FEDERATIONS[:2]]
        receipt = gate.evaluate(atts)
        self.assertEqual(receipt.status, InterdictionStatus.PENDING)

    def test_dissent_recorded(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation(f) for f in FEDERATIONS[:3]]
        receipt = gate.evaluate(atts, dissent_log=("fed-delta objects: evidence insufficient",))
        self.assertEqual(len(receipt.dissent_log), 1)
        self.assertIn("evidence insufficient", receipt.dissent_log[0])

    def test_non_ratified_attester_rejected(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation("fed-outsider")]
        with self.assertRaises(ValueError):
            gate.evaluate(atts)

    def test_duplicate_attester_rejected(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation("fed-alpha"), self._attestation("fed-alpha")]
        with self.assertRaises(ValueError):
            gate.evaluate(atts)

    def test_duplicate_federation_rejected(self):
        with self.assertRaises(ValueError):
            InterdictionGate(PROPOSAL, ("fed-alpha", "fed-alpha"))

    def test_empty_federations_rejected(self):
        with self.assertRaises(ValueError):
            InterdictionGate(PROPOSAL, tuple())

    def test_deterministic_hash(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation(f) for f in FEDERATIONS[:3]]
        r1 = gate.evaluate(atts)
        r2 = gate.evaluate(atts)
        self.assertEqual(r1.receipt_hash, r2.receipt_hash)

    def test_verifier_accepts(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation(f) for f in FEDERATIONS]
        receipt = gate.evaluate(atts)
        self.assertTrue(InterdictionGateVerifier.verify(receipt))

    def test_tamper_detected(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation(f) for f in FEDERATIONS]
        receipt = gate.evaluate(atts)
        tampered = InterdictionReceipt(
            proposal=receipt.proposal,
            status=receipt.status,
            attestations=receipt.attestations,
            dissent_log=receipt.dissent_log,
            receipt_hash="0" * 64,
        )
        self.assertFalse(InterdictionGateVerifier.verify(tampered))

    def test_markdown_zero_script(self):
        gate = InterdictionGate(PROPOSAL, FEDERATIONS)
        atts = [self._attestation(f) for f in FEDERATIONS]
        receipt = gate.evaluate(atts, dissent_log=("objection noted",))
        md = InterdictionMarkdownRenderer.render(receipt)
        self.assertNotIn("<script", md)
        self.assertIn("mesh-zeta", md)
        self.assertIn("objection noted", md)


if __name__ == "__main__":
    unittest.main()
