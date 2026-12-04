"""Twelve-path test suite for census_roll_query."""
import hashlib
import json
import pytest

from census_roll_query import CensusRollQuery, CensusRollNotFound, CensusRollEntry


BASE_INDEX = {
    "election-001": {
        "ratification_dossier_hash": "a" * 64,
        "brief_dossier_hash": "b" * 64,
        "sequence_number": 1,
        "sealed_at": "2026-12-01T00:00:00Z",
    },
    "election-002": {
        "ratification_dossier_hash": "c" * 64,
        "brief_dossier_hash": "d" * 64,
        "sequence_number": 2,
        "sealed_at": "2026-12-02T00:00:00Z",
    },
}


def test_single_hit():
    q = CensusRollQuery(BASE_INDEX)
    entry = q.query("election-001")
    assert entry.election_id == "election-001"
    assert entry.sequence_number == 1
    assert entry.ratification_dossier_hash == "a" * 64


def test_single_miss():
    q = CensusRollQuery(BASE_INDEX)
    with pytest.raises(CensusRollNotFound):
        q.query("election-999")


def test_batch_mixed():
    q = CensusRollQuery(BASE_INDEX)
    results = q.batch_query(["election-001", "election-999", "election-002"])
    assert results["election-001"] is not None
    assert results["election-999"] is None
    assert results["election-002"].sequence_number == 2
    assert list(results.keys()) == ["election-001", "election-999", "election-002"]


def test_duplicate_election_id_rejection():
    q = CensusRollQuery(BASE_INDEX)
    with pytest.raises(ValueError, match="duplicate election IDs"):
        q.batch_query(["election-001", "election-001"])


def test_empty_roll_safety():
    with pytest.raises(ValueError):
        CensusRollQuery({})


def test_hash_stability():
    q1 = CensusRollQuery(BASE_INDEX)
    q2 = CensusRollQuery(dict(reversed(list(BASE_INDEX.items()))))
    assert q1.seal() == q2.seal()


def test_tamper_detection():
    q = CensusRollQuery(BASE_INDEX)
    sealed = q.seal()
    tampered = dict(BASE_INDEX)
    tampered["election-001"] = dict(tampered["election-001"])
    tampered["election-001"]["ratification_dossier_hash"] = "e" * 64
    q2 = CensusRollQuery(tampered)
    assert q.seal() != q2.seal()


def test_renderer_cleanliness():
    q = CensusRollQuery(BASE_INDEX)
    md = q.to_markdown()
    assert "<script" not in md.lower()
    assert "election-001" in md
    assert "election-002" in md


def test_entry_hash_deterministic():
    q = CensusRollQuery(BASE_INDEX)
    e1 = q.query("election-001")
    e2 = q.query("election-001")
    assert e1.entry_hash() == e2.entry_hash()


def test_missing_required_field_rejection():
    bad = {"election-001": {"ratification_dossier_hash": "a" * 64}}
    with pytest.raises(ValueError, match="missing required fields"):
        CensusRollQuery(bad)


def test_negative_sequence_rejection():
    bad = dict(BASE_INDEX)
    bad["election-001"] = dict(bad["election-001"])
    bad["election-001"]["sequence_number"] = -1
    with pytest.raises(ValueError, match="invalid sequence number"):
        CensusRollQuery(bad)
