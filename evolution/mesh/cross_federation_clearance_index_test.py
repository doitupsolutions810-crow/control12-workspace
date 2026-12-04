"""Tests for cross_federation_clearance_index."""

import hashlib
import json

from cross_federation_clearance_index import (
    ClearanceIndexMarkdownRenderer,
    ClearanceIndexReading,
    ClearanceIndexVerifier,
    ClearanceStatus,
    CrisisClass,
    CrossFederationClearanceIndex,
    FederationClearanceRecord,
)


def _rec(
    fed: str,
    vote: str,
    cls: CrisisClass,
    status: ClearanceStatus,
    breaches: int = 0,
    near_misses: int = 0,
    weight: float = 0.0,
    sealed_at: str = "2026-12-04T20:00:00Z",
) -> FederationClearanceRecord:
    base = {
        "federation_id": fed,
        "vote_id": vote,
        "crisis_class": cls.value,
        "status": status.value,
        "breach_count": breaches,
        "near_miss_count": near_misses,
        "composite_weight": weight,
        "clearance_hash": "abc123",
        "sealed_at": sealed_at,
    }
    h = hashlib.sha256(
        json.dumps(base, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    base["clearance_hash"] = h
    return FederationClearanceRecord(
        federation_id=fed,
        vote_id=vote,
        crisis_class=cls,
        status=status,
        breach_count=breaches,
        near_miss_count=near_misses,
        composite_weight=weight,
        clearance_hash=h,
        sealed_at=sealed_at,
    )


def test_existential_breach_query():
    idx = CrossFederationClearanceIndex()
    idx.add_record(
        _rec("fed-a", "v1", CrisisClass.EXISTENTIAL, ClearanceStatus.BLOCKED, breaches=2)
    )
    idx.add_record(
        _rec("fed-b", "v2", CrisisClass.EXISTENTIAL, ClearanceStatus.SAFE)
    )
    breaches = idx.query_existential_breaches()
    assert len(breaches) == 1
    assert breaches[0].federation_id == "fed-a"
    assert "fed-a" in idx.federations_with_existential_breaches()
    assert "fed-b" not in idx.federations_with_existential_breaches()


def test_class_risk_summary():
    idx = CrossFederationClearanceIndex()
    idx.add_record(
        _rec("fed-a", "v1", CrisisClass.EXISTENTIAL, ClearanceStatus.BLOCKED, breaches=1)
    )
    idx.add_record(
        _rec("fed-a", "v2", CrisisClass.EXISTENTIAL, ClearanceStatus.NEAR_MISS, near_misses=1)
    )
    idx.add_record(
        _rec("fed-b", "v3", CrisisClass.EXISTENTIAL, ClearanceStatus.SAFE)
    )
    reading = idx.build_reading()
    exo = [s for s in reading.summaries if s.crisis_class == CrisisClass.EXISTENTIAL][0]
    assert exo.total_records == 3
    assert exo.blocked_count == 1
    assert exo.near_miss_count == 1
    assert exo.safe_count == 1
    assert exo.federations_represented == 2
    assert exo.breach_rate == 1 / 3
    assert exo.risk_score > 0.0


def test_highest_risk_class():
    idx = CrossFederationClearanceIndex()
    idx.add_record(
        _rec("fed-a", "v1", CrisisClass.ADVISORY, ClearanceStatus.SAFE)
    )
    idx.add_record(
        _rec("fed-b", "v2", CrisisClass.EXISTENTIAL, ClearanceStatus.BLOCKED, breaches=3, weight=0.9)
    )
    reading = idx.build_reading()
    assert reading.highest_risk_class == CrisisClass.EXISTENTIAL
    assert reading.total_federations == 2
    assert reading.total_records == 2


def test_deterministic_hash():
    idx1 = CrossFederationClearanceIndex()
    idx1.add_record(
        _rec("fed-a", "v1", CrisisClass.SYSTEMIC, ClearanceStatus.NEAR_MISS, near_misses=2)
    )
    idx2 = CrossFederationClearanceIndex()
    idx2.add_record(
        _rec("fed-a", "v1", CrisisClass.SYSTEMIC, ClearanceStatus.NEAR_MISS, near_misses=2)
    )
    r1 = idx1.build_reading()
    r2 = idx2.build_reading()
    assert r1.index_hash == r2.index_hash


def test_duplicate_record_rejected():
    idx = CrossFederationClearanceIndex()
    idx.add_record(
        _rec("fed-a", "v1", CrisisClass.ROUTINE, ClearanceStatus.SAFE)
    )
    try:
        idx.add_record(
            _rec("fed-a", "v1", CrisisClass.ROUTINE, ClearanceStatus.BLOCKED, breaches=1)
        )
        assert False, "expected ClearanceIndexError"
    except ClearanceIndexError:
        pass


def test_verifier_accepts_valid():
    idx = CrossFederationClearanceIndex()
    idx.add_record(
        _rec("fed-a", "v1", CrisisClass.EXISTENTIAL, ClearanceStatus.SAFE)
    )
    reading = idx.build_reading()
    assert ClearanceIndexVerifier.verify(reading, idx) is True


def test_verifier_rejects_tampered():
    idx = CrossFederationClearanceIndex()
    idx.add_record(
        _rec("fed-a", "v1", CrisisClass.EXISTENTIAL, ClearanceStatus.SAFE)
    )
    reading = idx.build_reading()
    tampered = ClearanceIndexReading(
        summaries=reading.summaries,
        total_records=reading.total_records,
        total_federations=reading.total_federations,
        highest_risk_class=reading.highest_risk_class,
        index_hash="0" * 64,
    )
    assert ClearanceIndexVerifier.verify(tampered, idx) is False


def test_markdown_renderer_no_scripts():
    idx = CrossFederationClearanceIndex()
    idx.add_record(
        _rec("fed-a", "v1", CrisisClass.SYSTEMIC, ClearanceStatus.BLOCKED, breaches=1)
    )
    md = ClearanceIndexMarkdownRenderer.render(idx.build_reading())
    assert "<script" not in md.lower()
    assert "Cross-Federation Clearance Index" in md
    assert "existential" not in md  # no existential records
    assert "systemic" in md


def test_empty_index_safety():
    idx = CrossFederationClearanceIndex()
    reading = idx.build_reading()
    assert reading.total_records == 0
    assert reading.highest_risk_class is None
    assert len(reading.summaries) == 4  # all four classes, empty
    md = ClearanceIndexMarkdownRenderer.render(reading)
    assert "Total records:** 0" in md
