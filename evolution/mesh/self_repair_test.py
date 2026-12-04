"""Tests for SelfRepair."""
from self_repair import SelfRepair, RepairAction


def test_full_repair_cycle():
    sr = SelfRepair()
    seals = sr.repair("sg-1", "root-majority", "root-laggard")
    assert len(seals) == 3
    assert seals[0].action == RepairAction.QUARANTINE
    assert seals[1].action == RepairAction.SPLICE
    assert seals[2].action == RepairAction.REVERIFY
    assert "sg-1" not in sr.quarantined


def test_splice_requires_quarantine():
    sr = SelfRepair()
    try:
        sr.splice("sg-2", "maj", "lag")
        assert False, "should have raised"
    except ValueError:
        pass


def test_all_seals_hashed():
    sr = SelfRepair()
    seals = sr.repair("sg-3", "r1", "r2")
    for s in seals:
        assert len(s.hash) == 64
