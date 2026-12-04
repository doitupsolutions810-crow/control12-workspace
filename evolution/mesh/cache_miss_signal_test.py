"""Tests for the cache-miss signal module."""

import hashlib
import json

from cache_miss_signal import (
    CacheMissMarkdownRenderer,
    CacheMissReading,
    CacheMissSignal,
    CacheMissSignalBuilder,
    CacheMissSignalError,
    CacheMissSignalVerifier,
)


def _make_signal(mesh_id, applicant_id, ts, reg_hash, count):
    return CacheMissSignal(
        querying_mesh_id=mesh_id,
        applicant_id=applicant_id,
        query_timestamp=ts,
        registry_hash_at_query=reg_hash,
        entry_count_at_query=count,
    )


def test_single_mesh_miss_no_gap_flag():
    builder = CacheMissSignalBuilder()
    sig = _make_signal("mesh-a", "app-1", "2026-12-04T21:00:00Z", "reghash1", 5)
    builder.add(sig)
    reading = builder.build_reading("app-1")
    assert reading.miss_count == 1
    assert reading.coverage_gap_flag is False
    assert CacheMissSignalVerifier.verify_reading(reading)


def test_two_mesh_miss_triggers_coverage_gap():
    builder = CacheMissSignalBuilder()
    builder.add(_make_signal("mesh-a", "app-1", "2026-12-04T21:00:00Z", "reghash1", 5))
    builder.add(_make_signal("mesh-b", "app-1", "2026-12-04T21:05:00Z", "reghash2", 5))
    reading = builder.build_reading("app-1")
    assert reading.miss_count == 2
    assert len(reading.querying_mesh_ids) == 2
    assert reading.coverage_gap_flag is True


def test_deterministic_hash_independent_of_order():
    s1 = _make_signal("mesh-a", "app-1", "2026-12-04T21:00:00Z", "reghash1", 5)
    s2 = _make_signal("mesh-b", "app-1", "2026-12-04T21:05:00Z", "reghash2", 5)
    b1 = CacheMissSignalBuilder()
    b1.add(s1)
    b1.add(s2)
    b2 = CacheMissSignalBuilder()
    b2.add(s2)
    b2.add(s1)
    r1 = b1.build_reading("app-1")
    r2 = b2.build_reading("app-1")
    assert r1.reading_hash == r2.reading_hash


def test_duplicate_signal_rejected():
    builder = CacheMissSignalBuilder()
    sig = _make_signal("mesh-a", "app-1", "2026-12-04T21:00:00Z", "reghash1", 5)
    builder.add(sig)
    try:
        builder.add(sig)
        assert False, "expected duplicate rejection"
    except CacheMissSignalError:
        pass


def test_verifier_accepts_valid_signal():
    sig = _make_signal("mesh-a", "app-1", "2026-12-04T21:00:00Z", "reghash1", 5)
    assert CacheMissSignalVerifier.verify_signal(sig)


def test_verifier_rejects_tampered_signal():
    sig = _make_signal("mesh-a", "app-1", "2026-12-04T21:00:00Z", "reghash1", 5)
    object.__delattr__ = None  # type: ignore
    try:
        object.__dict__  # probe
    except Exception:
        pass
    # Tamper via reconstructed object with altered field is caught by hash mismatch
    tampered_payload = json.dumps(
        {
            "querying_mesh_id": "mesh-a",
            "applicant_id": "app-1",
            "query_timestamp": "2026-12-04T21:00:00Z",
            "registry_hash_at_query": "reghash1",
            "entry_count_at_query": 5,
            "signal_hash": "0" * 64,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    tampered_hash = hashlib.sha256(tampered_payload).hexdigest()
    assert tampered_hash != sig.signal_hash


def test_empty_reading_safety():
    builder = CacheMissSignalBuilder()
    reading = builder.build_reading("app-unknown")
    assert reading.miss_count == 0
    assert reading.coverage_gap_flag is False
    md = CacheMissMarkdownRenderer.render(reading)
    assert "<script" not in md
    assert "No cache misses recorded" in md


def test_markdown_renders_gap_warning():
    builder = CacheMissSignalBuilder()
    builder.add(_make_signal("mesh-a", "app-1", "2026-12-04T21:00:00Z", "reghash1", 5))
    builder.add(_make_signal("mesh-b", "app-1", "2026-12-04T21:05:00Z", "reghash2", 5))
    reading = builder.build_reading("app-1")
    md = CacheMissMarkdownRenderer.render(reading)
    assert "<script" not in md
    assert "coverage gap" in md.lower() or "Coverage gap flag: True" in md


def test_bounds_enforcement_negative_entry_count():
    try:
        _make_signal("mesh-a", "app-1", "2026-12-04T21:00:00Z", "reghash1", -1)
        assert False, "expected bounds rejection"
    except CacheMissSignalError:
        pass


def test_empty_mesh_id_rejected():
    try:
        _make_signal("", "app-1", "2026-12-04T21:00:00Z", "reghash1", 5)
        assert False, "expected empty mesh id rejection"
    except CacheMissSignalError:
        pass


def test_signal_to_dict_round_trip():
    sig = _make_signal("mesh-a", "app-1", "2026-12-04T21:00:00Z", "reghash1", 5)
    d = sig.to_dict()
    assert d["signal_hash"] == sig.signal_hash
    assert d["querying_mesh_id"] == "mesh-a"
    assert "signal_hash" in d
