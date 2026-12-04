"""Tests for ScenarioPairGenerator."""
from scenario_pair_generator import ScenarioPairGenerator


def test_downgraded_scar_produces_passing_pair():
    gen = ScenarioPairGenerator()
    pair = gen.generate_pair("scar-1", "root-abc", "fatal", "contextual")
    assert pair.old_classification == "fatal"
    assert pair.new_classification == "contextual"
    assert pair.verify()


def test_escalated_scar_pair_structure():
    gen = ScenarioPairGenerator()
    pair = gen.generate_pair("scar-2", "root-def", "contextual", "fatal")
    assert "fatal" in pair.new_rule_scenario
    assert pair.verify()


def test_deduplicate_identical_root_causes():
    gen = ScenarioPairGenerator()
    gen.generate_pair("scar-1", "root-abc", "fatal", "contextual")
    gen.generate_pair("scar-3", "root-abc", "fatal", "contextual")
    unique = gen.deduplicate_by_root_cause()
    assert len(unique) == 1


def test_pair_seal_deterministic():
    gen1 = ScenarioPairGenerator()
    gen2 = ScenarioPairGenerator()
    p1 = gen1.generate_pair("scar-1", "root-abc", "fatal", "contextual")
    p2 = gen2.generate_pair("scar-1", "root-abc", "fatal", "contextual")
    assert p1.pair_seal == p2.pair_seal
