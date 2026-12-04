"""Tests for ScarReclassificationCrossSign."""
from scar_reclassification_cross_sign import ScarReclassificationCrossSign


def test_unilateral_downgrade_blocks():
    cs = ScarReclassificationCrossSign()
    cs.ratified_bridges = {"mesh-a", "mesh-b", "mesh-c"}
    receipt = cs.propose_reclassification("scar-1", "fatal", "contextual", "mesh-a")
    cs.attest(receipt, "mesh-a")
    assert not cs.try_commit(receipt)


def test_majority_cross_sign_seals():
    cs = ScarReclassificationCrossSign()
    cs.ratified_bridges = {"mesh-a", "mesh-b", "mesh-c"}
    receipt = cs.propose_reclassification("scar-1", "fatal", "contextual", "mesh-a")
    cs.attest(receipt, "mesh-a")
    cs.attest(receipt, "mesh-b")
    assert cs.try_commit(receipt)
    assert receipt.verify()


def test_dissent_recorded_not_discarded():
    cs = ScarReclassificationCrossSign()
    cs.ratified_bridges = {"mesh-a", "mesh-b", "mesh-c"}
    receipt = cs.propose_reclassification("scar-1", "fatal", "contextual", "mesh-a")
    cs.attest(receipt, "mesh-a")
    cs.attest(receipt, "mesh-b")
    cs.record_dissent(receipt, "mesh-c")
    assert "mesh-c" in receipt.dissent
    cs.try_commit(receipt)
    assert receipt.dissent == ["mesh-c"]
