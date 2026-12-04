"""Tests for the module fitness function."""

import hashlib
import json
import pytest

from module_fitness import (
    FitnessFunction,
    FitnessLedger,
    FitnessSignal,
    ModuleFitness,
    STALE_WITNESS_DAYS,
)


def test_fresh_witness_scores_high():
    ff = FitnessFunction()
    signal = FitnessSignal(witness_age_days=1, climate_score=0.9, suite_pass_rate=1.0, relitigation_count=0)
    result = ff.compute("courier_election", signal)
    assert result.score > 0.85
    assert result.breakdown["witness_freshness"] > 0.95


def test_stale_witness_decays_score():
    ff = FitnessFunction()
    fresh = ff.compute("route_memory", FitnessSignal(witness_age_days=5))
    stale = ff.compute("route_memory", FitnessSignal(witness_age_days=STALE_WITNESS_DAYS))
    assert stale.score < fresh.score
    assert stale.breakdown["witness_freshness"] == 0.0


def test_relitigation_punishes_fitness():
    ff = FitnessFunction()
    clean = ff.compute("divergence_repair", FitnessSignal(relitigation_count=0))
    punished = ff.compute("divergence_repair", FitnessSignal(relitigation_count=5))
    assert punished.score < clean.score
    assert punished.breakdown["relitigation_cost"] == 0.0


def test_deterministic_hash():
    ff = FitnessFunction()
    signal = FitnessSignal(witness_age_days=10, climate_score=0.8)
    a = ff.compute("test_mod", signal)
    b = ff.compute("test_mod", signal)
    assert a.payload_hash == b.payload_hash
    # Recompute independently to prove any auditor can verify
    payload = {"module": "test_mod", "score": a.score, "breakdown": a.breakdown, "sealed_at": a.sealed_at}
    expected = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    assert a.payload_hash == expected


def test_ledger_ranks_and_starves():
    ledger = FitnessLedger()
    ff = FitnessFunction()
    ledger.record(ff.compute("alpha", FitnessSignal(witness_age_days=2, climate_score=0.95)))
    ledger.record(ff.compute("beta", FitnessSignal(witness_age_days=80, relitigation_count=4)))
    ledger.record(ff.compute("gamma", FitnessSignal(witness_age_days=200, climate_score=0.1, relitigation_count=5)))
    ranking = ledger.ranking()
    assert ranking[0].module_name == "alpha"
    assert ranking[-1].module_name == "gamma"
    starving = ledger.starving(threshold=0.3)
    assert "gamma" in starving
    assert "alpha" not in starving


def test_fitness_clause_as_preamble_input():
    """The standing clause: modules below threshold are retirement candidates."""
    ledger = FitnessLedger()
    ff = FitnessFunction()
    for name, age, relit in [("keep", 3, 0), ("retire", 100, 5)]:
        ledger.record(ff.compute(name, FitnessSignal(witness_age_days=age, relitigation_count=relit)))
    clause_verdict = {m: "retain" if m not in ledger.starving() else "retire" for m in ["keep", "retire"]}
    assert clause_verdict["keep"] == "retain"
    assert clause_verdict["retire"] == "retire"
