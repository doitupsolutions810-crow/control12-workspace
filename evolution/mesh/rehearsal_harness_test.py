"""Tests for RehearsalHarness."""
from rehearsal_harness import RehearsalHarness, DrillPhase


def test_clean_succession_cycle():
    h = RehearsalHarness()
    result = h.run_drill()
    assert result["lost_seals"] == 0
    assert result["out_of_scope_accepted"] == 0
    assert result["steward"] == "peer-a"
    phases = [e.phase for e in h.entries]
    assert DrillPhase.HEARTBEAT_KILL in phases
    assert DrillPhase.STEWARD_ELECTION in phases
    assert DrillPhase.HANDOFF in phases
    assert DrillPhase.COMPLETE in phases


def test_scope_cap_holds():
    h = RehearsalHarness()
    h.run_drill()
    blocked = [e for e in h.entries if "blocked constitution_amendment" in e.detail]
    assert len(blocked) == 1


def test_all_drill_entries_sealed():
    h = RehearsalHarness()
    h.run_drill()
    for e in h.entries:
        assert e.seal_hash != ""
        assert len(e.seal_hash) == 64
