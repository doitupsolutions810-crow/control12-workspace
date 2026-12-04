"""Tests for ratification_brief_crossref.py — ten paths."""

from ratification_brief_crossref import (
    CrossRefError,
    CrossrefIndexVerifier,
    CrossrefMarkdownRenderer,
    CrossReferenceEntry,
    CrossReferenceReading,
    RatificationBriefCrossref,
)


RAT = [
    {"election_id": "e1", "dossier_hash": "r1" * 16, "sealed_at": "2026-01-01T00:00:00Z"},
    {"election_id": "e2", "dossier_hash": "r2" * 16, "sealed_at": "2026-02-01T00:00:00Z"},
    {"election_id": "e3", "dossier_hash": "r3" * 16, "sealed_at": "2026-03-01T00:00:00Z"},
]
BRIEF = [
    {"election_id": "e1", "brief_hash": "b1" * 16, "sealed_at": "2026-01-01T00:00:00Z"},
    {"election_id": "e2", "brief_hash": "b2" * 16, "sealed_at": "2026-02-01T00:00:00Z"},
    {"election_id": "e4", "brief_hash": "b4" * 16, "sealed_at": "2026-04-01T00:00:00Z"},
]


def test_parallel_walk_pairs_correctly():
    x = RatificationBriefCrossref(RAT, BRIEF)
    reading = x.index()
    assert reading.paired_count == 2
    assert reading.unpaired_ratification == 1
    assert reading.unpaired_brief == 1
    assert CrossrefIndexVerifier.verify(x, reading)


def test_unpaired_ratification_surfaced():
    x = RatificationBriefCrossref(RAT, BRIEF)
    reading = x.index()
    assert reading.unpaired_ratification == 1
    assert "e3" not in [e.election_id for e in reading.entries]


def test_unpaired_brief_surfaced():
    x = RatificationBriefCrossref(RAT, BRIEF)
    reading = x.index()
    assert reading.unpaired_brief == 1
    assert "e4" not in [e.election_id for e in reading.entries]


def test_duplicate_ratification_election_id_rejected():
    bad = RAT + [RAT[0]]
    try:
        RatificationBriefCrossref(bad, BRIEF)
        assert False, "should have raised"
    except CrossRefError:
        pass


def test_duplicate_brief_election_id_rejected():
    bad = BRIEF + [BRIEF[0]]
    try:
        RatificationBriefCrossref(RAT, bad)
        assert False, "should have raised"
    except CrossRefError:
        pass


def test_deterministic_tip():
    x = RatificationBriefCrossref(RAT, BRIEF)
    r1 = x.index()
    r2 = x.index()
    assert r1.index_tip_hash == r2.index_tip_hash


def test_entry_hash_deterministic():
    e1 = CrossReferenceEntry(
        sequence=0, election_id="e1", ratification_dossier_hash="r1" * 16,
        brief_dossier_hash="b1" * 16, sealed_at="t",
    )
    e2 = CrossReferenceEntry(
        sequence=0, election_id="e1", ratification_dossier_hash="r1" * 16,
        brief_dossier_hash="b1" * 16, sealed_at="t",
    )
    assert e1.canonical_hash() == e2.canonical_hash()


def test_tamper_detection():
    x = RatificationBriefCrossref(RAT, BRIEF)
    reading = x.index()
    # corrupt an entry hash in the reading
    corrupted = CrossReferenceReading(
        entries=reading.entries,
        index_tip_hash="0" * 64,
        paired_count=reading.paired_count,
        unpaired_ratification=reading.unpaired_ratification,
        unpaired_brief=reading.unpaired_brief,
    )
    assert CrossrefIndexVerifier.verify(x, corrupted) is False


def test_zero_script_markdown():
    x = RatificationBriefCrossref(RAT, BRIEF)
    reading = x.index()
    md = CrossrefMarkdownRenderer.render(reading)
    assert "<script" not in md.lower()
    assert "Cross-Reference" in md


def test_empty_index_safety():
    x = RatificationBriefCrossref([], [])
    reading = x.index()
    assert reading.paired_count == 0
    assert reading.index_tip_hash == ""
    assert CrossrefIndexVerifier.verify(x, reading)
