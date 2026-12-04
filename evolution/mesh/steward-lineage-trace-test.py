"""Tests for steward_lineage_trace.py — six paths."""

import hashlib
import json

from steward_lineage_trace import (
    LineageTraceVerifier,
    StewardLineageTrace,
    StewardTermRecord,
    Temperament,
)


def _term(steward_id, term_number, stab, risk, div=0.0, align=0.8, mandate=0.7):
    return StewardTermRecord(
        steward_id=steward_id,
        term_number=term_number,
        stabilizer_score=stab,
        risk_taker_score=risk,
        divergence_projection_read=div,
        chamber_alignment=align,
        mandate_score=mandate,
    )


def test_stabilizer_lineage_seals_and_queries():
    trace = StewardLineageTrace()
    t1 = _term("s1", 1, 0.9, 0.2)
    t2 = _term("s1", 2, 0.85, 0.25)
    seal1 = trace.record_term(t1)
    seal2 = trace.record_term(t2)
    assert seal2.length == 2
    assert LineageTraceVerifier.verify(seal2)
    assert trace.dominant_temperament("s1") == Temperament.STABILIZER
    assert trace.temperament_trend("s1") == "stable"


def test_risk_taker_detected():
    trace = StewardLineageTrace()
    trace.record_term(_term("s2", 1, 0.2, 0.9))
    trace.record_term(_term("s2", 2, 0.25, 0.85))
    assert trace.dominant_temperament("s2") == Temperament.RISK_TAKER
    assert trace.temperament_trend("s2") == "stable"


def test_destabilizing_trend():
    trace = StewardLineageTrace()
    trace.record_term(_term("s3", 1, 0.8, 0.3))
    trace.record_term(_term("s3", 2, 0.5, 0.6))
    trace.record_term(_term("s3", 3, 0.2, 0.9))
    assert trace.temperament_trend("s3") == "destabilizing"


def test_stabilizing_trend():
    trace = StewardLineageTrace()
    trace.record_term(_term("s4", 1, 0.2, 0.8))
    trace.record_term(_term("s4", 2, 0.5, 0.5))
    trace.record_term(_term("s4", 3, 0.8, 0.2))
    assert trace.temperament_trend("s4") == "stabilizing"


def test_tampered_seal_rejected():
    trace = StewardLineageTrace()
    trace.record_term(_term("s5", 1, 0.7, 0.3))
    seal = trace.lineage("s5")
    # Tamper: recompute chain hash with altered record
    tampered_hash = hashlib.sha256(b"tampered").hexdigest()
    from steward_lineage_trace import LineageSeal
    bad = LineageSeal(steward_id="s5", records=seal.records, chain_hash=tampered_hash)
    assert not LineageTraceVerifier.verify(bad)


def test_deterministic_recompute():
    t = StewardTermRecord("s6", 1, 0.6, 0.4, 0.1, 0.7, 0.8)
    h1 = t.payload_hash()
    h2 = t.payload_hash()
    assert h1 == h2
    trace_a = StewardLineageTrace()
    trace_b = StewardLineageTrace()
    trace_a.record_term(t)
    trace_b.record_term(t)
    assert trace_a.lineage("s6").chain_hash == trace_b.lineage("s6").chain_hash


def test_empty_lineage():
    trace = StewardLineageTrace()
    assert trace.dominant_temperament("nobody") is None
    assert trace.temperament_trend("nobody") is None
    seal = trace.lineage("nobody")
    assert seal.length == 0
    assert LineageTraceVerifier.verify(seal)


if __name__ == "__main__":
    test_stabilizer_lineage_seals_and_queries()
    test_risk_taker_detected()
    test_destabilizing_trend()
    test_stabilizing_trend()
    test_tampered_seal_rejected()
    test_deterministic_recompute()
    test_empty_lineage()
    print("7 of 7 green")
