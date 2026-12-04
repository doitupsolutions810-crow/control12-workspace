from evolution.mesh.census_roll_query_v2 import CensusRollQueryV2, CensusRollNotFound, CensusRollEntryV2
from dataclasses import asdict


def make_index():
    return {
        "elec-1": {"ratification_dossier_hash": "r" * 64, "brief_dossier_hash": "b" * 64,
                   "binding_hash": "c" * 64, "sequence_number": 0, "sealed_at": "2026-12-04T20:00:00Z"},
        "elec-2": {"ratification_dossier_hash": "r2" * 32, "brief_dossier_hash": "b2" * 32,
                   "binding_hash": "c2" * 32, "sequence_number": 1, "sealed_at": "2026-12-04T21:00:00Z"},
    }


def test_clean_query_returns_binding():
    q = CensusRollQueryV2(make_index())
    e = q.query("elec-1")
    assert e.binding_hash == "c" * 64
    assert e.sequence_number == 0


def test_missing_binding_hash_rejected():
    bad = make_index()
    del bad["elec-1"]["binding_hash"]
    try:
        CensusRollQueryV2(bad)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_empty_binding_hash_rejected():
    bad = make_index()
    bad["elec-1"]["binding_hash"] = ""
    try:
        CensusRollQueryV2(bad)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_not_found():
    q = CensusRollQueryV2(make_index())
    try:
        q.query("nope")
        assert False, "expected CensusRollNotFound"
    except CensusRollNotFound:
        pass


def test_batch_mixed_results():
    q = CensusRollQueryV2(make_index())
    res = q.batch_query(["elec-1", "elec-9"])
    assert res["elec-1"] is not None
    assert res["elec-9"] is None


def test_duplicate_batch_ids_rejected():
    q = CensusRollQueryV2(make_index())
    try:
        q.batch_query(["elec-1", "elec-1"])
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_seal_deterministic():
    q1 = CensusRollQueryV2(make_index())
    q2 = CensusRollQueryV2(make_index())
    assert q1.seal() == q2.seal()


def test_seal_changes_on_binding_change():
    idx = make_index()
    s1 = CensusRollQueryV2(idx).seal()
    idx["elec-1"]["binding_hash"] = "d" * 64
    s2 = CensusRollQueryV2(idx).seal()
    assert s1 != s2


def test_negative_sequence_rejected():
    bad = make_index()
    bad["elec-1"]["sequence_number"] = -1
    try:
        CensusRollQueryV2(bad)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_empty_index_rejected():
    try:
        CensusRollQueryV2({})
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_markdown_clean():
    md = CensusRollQueryV2(make_index()).to_markdown()
    assert "<script" not in md.lower()
    assert "elec-1" in md
    assert "c" * 12 in md


def test_entry_hash_deterministic():
    q = CensusRollQueryV2(make_index())
    e1 = q.query("elec-1")
    e2 = q.query("elec-1")
    assert e1.entry_hash() == e2.entry_hash()


def test_round_trip_dict():
    q = CensusRollQueryV2(make_index())
    e = q.query("elec-2")
    e2 = CensusRollEntryV2(**asdict(e))
    assert e2.entry_hash() == e.entry_hash()
