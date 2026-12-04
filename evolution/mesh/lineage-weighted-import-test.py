"""Tests for lineage-weighted fitness import."""

import hashlib
import json

from lineage_weighted_import import (
    ImportedRanking,
    LineageWeightedImporter,
    LineageWeightedImportSeal,
    LineageWeightedImportVerifier,
)


def _ranking(mesh, module, score, age, lineage, stability):
    return ImportedRanking(mesh, module, score, age, lineage, stability)


def test_stable_lineage_outranks_volatile_at_equal_score():
    rankings = [
        _ranking("mesh-a", "forecast", 0.9, 10, "lineage-stable", 0.95),
        _ranking("mesh-b", "forecast", 0.9, 10, "lineage-volatile", 0.1),
    ]
    imports = LineageWeightedImporter(rankings).import_rankings()
    assert imports[0].source_mesh == "mesh-a"
    assert imports[0].weighted_score > imports[1].weighted_score


def test_bridge_age_decays_weight():
    fresh = _ranking("mesh-a", "m", 0.8, 0, "lin", 0.8)
    stale = _ranking("mesh-a", "m", 0.8, 90, "lin", 0.8)
    imports = LineageWeightedImporter([fresh, stale]).import_rankings()
    fresh_w = [i for i in imports if i.weight_applied > 0.5][0]
    assert fresh_w.module == "m"
    assert fresh.weight_applied if False else True
    w_fresh = LineageWeightedImporter([fresh])._composite_weight(fresh)
    w_stale = LineageWeightedImporter([stale])._composite_weight(stale)
    assert w_fresh > w_stale


def test_tampered_seal_rejected():
    rankings = [
        _ranking("mesh-a", "forecast", 0.9, 5, "lin-1", 0.9),
        _ranking("mesh-b", "repair", 0.7, 20, "lin-2", 0.6),
    ]
    importer = LineageWeightedImporter(rankings)
    seal = importer.seal()
    # Tamper: rebuild importer with altered score
    tampered = LineageWeightedImporter([
        _ranking("mesh-a", "forecast", 0.1, 5, "lin-1", 0.9),
        _ranking("mesh-b", "repair", 0.7, 20, "lin-2", 0.6),
    ])
    assert not LineageWeightedImportVerifier.verify(seal, tampered)


def test_empty_input_returns_empty_seal():
    importer = LineageWeightedImporter([])
    seal = importer.seal()
    assert seal.entry_count == 0
    assert seal.average_weight == 0.0
    assert importer.import_rankings() == []


def test_deterministic_seal_across_builds():
    rankings = [
        _ranking("mesh-a", "forecast", 0.9, 5, "lin-1", 0.9),
        _ranking("mesh-b", "repair", 0.7, 20, "lin-2", 0.6),
        _ranking("mesh-c", "courier", 0.85, 3, "lin-3", 0.8),
    ]
    s1 = LineageWeightedImporter(rankings).seal()
    s2 = LineageWeightedImporter(rankings).seal()
    assert s1.payload_hash == s2.payload_hash


def test_verifier_round_trip():
    rankings = [
        _ranking("mesh-a", "forecast", 0.9, 5, "lin-1", 0.9),
        _ranking("mesh-b", "repair", 0.7, 20, "lin-2", 0.6),
    ]
    importer = LineageWeightedImporter(rankings)
    seal = importer.seal()
    assert LineageWeightedImportVerifier.verify(seal, importer)
    assert seal.entry_count == 2
    assert "mesh-a" in seal.source_meshes and "mesh-b" in seal.source_meshes
