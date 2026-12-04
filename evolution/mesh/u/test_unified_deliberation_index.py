"""Tests for UnifiedDeliberationIndex."""
import hashlib
from unified_deliberation_index import UnifiedDeliberationIndex, DeliberationEntry


def _entry(entry_type, entry_id, payload_hash, timestamp):
    e = DeliberationEntry(entry_type, entry_id, payload_hash, timestamp)
    e.seal_entry()
    return e


def test_add_and_query_by_type():
    idx = UnifiedDeliberationIndex()
    e = _entry("crisis_marker", "cm-1", "abc", "2026-12-01T00:00:00Z")
    idx.add_entry(e)
    results = idx.query_by_type("crisis_marker")
    assert len(results) == 1
    assert results[0].entry_id == "cm-1"


def test_query_by_id_found_and_missing():
    idx = UnifiedDeliberationIndex()
    idx.add_entry(_entry("promotion", "p-1", "def", "2026-12-02T00:00:00Z"))
    assert idx.query_by_id("p-1") is not None
    assert idx.query_by_id("missing") is None


def test_index_seal_deterministic():
    idx1 = UnifiedDeliberationIndex()
    idx1.add_entry(_entry("crisis_marker", "cm-1", "abc", "2026-12-01T00:00:00Z"))
    idx2 = UnifiedDeliberationIndex()
    idx2.add_entry(_entry("crisis_marker", "cm-1", "abc", "2026-12-01T00:00:00Z"))
    assert idx1.index_seal == idx2.index_seal


def test_tampered_entry_fails_verification():
    idx = UnifiedDeliberationIndex()
    e = _entry("threshold", "t-1", "ghi", "2026-12-03T00:00:00Z")
    idx.add_entry(e)
    e.payload_hash = "tampered"
    assert not idx.verify_index()


def test_round_trip_serialization():
    idx = UnifiedDeliberationIndex()
    idx.add_entry(_entry("steward_lineage", "sl-1", "jkl", "2026-12-04T00:00:00Z"))
    restored = UnifiedDeliberationIndex.from_dict(idx.to_dict())
    assert restored.verify_index()
    assert len(restored.entries) == 1
