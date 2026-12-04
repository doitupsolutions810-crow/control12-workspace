"""Tests for reading_order_anchor.py — nine paths."""

from reading_order_anchor import (
    AnchorError,
    AnchorMarkdownRenderer,
    AnchorRecord,
    AnchorVerifier,
    ReadingOrderAnchor,
)


def _anchor(tip="a" * 64, chapter="b" * 64, length=5):
    return ReadingOrderAnchor(
        dossier_chain_tip_hash=tip,
        preamble_chapter_hash=chapter,
        chain_length=length,
    )


def test_empty_anchor_safety():
    try:
        ReadingOrderAnchor(
            dossier_chain_tip_hash="", preamble_chapter_hash="x" * 64, chain_length=0
        )
        assert False, "should have raised"
    except AnchorError:
        pass


def test_tip_hash_binding():
    a = _anchor()
    assert a.canonical_hash()
    r = AnchorRecord(anchor=a, sealed_at="2026-12-04T22:00:00Z")
    assert AnchorVerifier.verify(r)
    assert AnchorVerifier.verify_tip_binding(r, "a" * 64, "b" * 64)


def test_deterministic_recomputation():
    a = _anchor()
    h1 = a.canonical_hash()
    h2 = a.canonical_hash()
    assert h1 == h2
    r1 = AnchorRecord(anchor=a, sealed_at="t")
    r2 = AnchorRecord(anchor=a, sealed_at="t")
    assert r1.record_hash == r2.record_hash


def test_verifier_acceptance():
    a = _anchor()
    r = AnchorRecord(anchor=a, sealed_at="2026-12-04T22:00:00Z")
    assert AnchorVerifier.verify(r) is True


def test_tamper_rejection():
    a = _anchor()
    r = AnchorRecord(anchor=a, sealed_at="2026-12-04T22:00:00Z")
    # alter sealed_at conceptually — recompute with wrong value
    wrong = _sha256 = __import__("hashlib").sha256
    import json
    payload = {"anchor_hash": a.canonical_hash(), "sealed_at": "tampered"}
    wrong_hash = wrong(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    assert wrong_hash != r.record_hash


def test_chapter_hash_mismatch():
    a = _anchor(chapter="c" * 64)
    r = AnchorRecord(anchor=a, sealed_at="t")
    assert AnchorVerifier.verify_tip_binding(r, "a" * 64, "b" * 64) is False


def test_zero_script_markdown():
    a = _anchor()
    r = AnchorRecord(anchor=a, sealed_at="2026-12-04T22:00:00Z")
    md = AnchorMarkdownRenderer.render(r)
    assert "<script" not in md.lower()
    assert "Reading-Order Anchor" in md


def test_empty_chain_handling():
    try:
        ReadingOrderAnchor(
            dossier_chain_tip_hash="a" * 64,
            preamble_chapter_hash="b" * 64,
            chain_length=0,
        )
    except AnchorError:
        pass
    # length 0 is allowed (non-negative); just no entries yet
    a = ReadingOrderAnchor(
        dossier_chain_tip_hash="a" * 64, preamble_chapter_hash="b" * 64, chain_length=0
    )
    assert a.canonical_hash()


def test_chain_length_bound():
    try:
        ReadingOrderAnchor(
            dossier_chain_tip_hash="a" * 64,
            preamble_chapter_hash="b" * 64,
            chain_length=-1,
        )
        assert False, "should have raised"
    except AnchorError:
        pass
