"""Tests for ratification_dossier_chain_index."""

import hashlib
import json

from ratification_dossier_chain_index import (
    DossierChainError,
    DossierChainIndexVerifier,
    DossierEntry,
    RatificationDossierChainIndex,
)


def _entry(seq, vote_hash, dossier_hash, appendix_types, sealed_at, prior=None):
    return DossierEntry(
        sequence=seq,
        vote_record_hash=vote_hash,
        dossier_hash=dossier_hash,
        appendix_count=len(appendix_types),
        appendix_types=tuple(appendix_types),
        sealed_at=sealed_at,
        prior_entry_hash=prior,
    )


def test_empty_index_safe():
    idx = RatificationDossierChainIndex(entries=[])
    reading = idx.reading()
    assert reading.total_dossiers == 0
    assert reading.chain_tip_hash == ""
    assert reading.total_appendices == 0
    assert "Total dossiers:** 0" in idx.render_markdown()
    assert DossierChainIndexVerifier.verify(idx, reading)


def test_single_entry_mesh_genesis():
    e = _entry(0, "vote-aaa", "dossier-111", ["clearance"], "2026-12-04T21:00:00Z")
    idx = RatificationDossierChainIndex(entries=[e])
    reading = idx.reading()
    assert reading.total_dossiers == 1
    assert reading.chain_tip_hash == e.canonical_hash()
    assert reading.total_appendices == 1
    assert DossierChainIndexVerifier.verify(idx, reading)


def test_two_entry_chain():
    e0 = _entry(0, "vote-aaa", "dossier-111", ["clearance"], "2026-12-04T21:00:00Z")
    e1 = _entry(
        1,
        "vote-bbb",
        "dossier-222",
        ["clearance", "gap_escalation"],
        "2026-12-04T22:00:00Z",
        prior=e0.canonical_hash(),
    )
    idx = RatificationDossierChainIndex(entries=[e0, e1])
    reading = idx.reading()
    assert reading.total_dossiers == 2
    assert reading.total_appendices == 3
    assert reading.chain_tip_hash == e1.canonical_hash()
    assert DossierChainIndexVerifier.verify(idx, reading)


def test_broken_prior_hash_rejects():
    e0 = _entry(0, "vote-aaa", "dossier-111", [], "2026-12-04T21:00:00Z")
    e1 = _entry(
        1,
        "vote-bbb",
        "dossier-222",
        [],
        "2026-12-04T22:00:00Z",
        prior="not-the-real-hash",
    )
    try:
        RatificationDossierChainIndex(entries=[e0, e1])
        assert False, "should have raised"
    except DossierChainError as ex:
        assert "prior_entry_hash" in str(ex)


def test_sequence_gap_rejects():
    e0 = _entry(0, "vote-aaa", "dossier-111", [], "2026-12-04T21:00:00Z")
    e1 = _entry(
        2,
        "vote-bbb",
        "dossier-222",
        [],
        "2026-12-04T22:00:00Z",
        prior=e0.canonical_hash(),
    )
    try:
        RatificationDossierChainIndex(entries=[e0, e1])
        assert False, "should have raised"
    except DossierChainError as ex:
        assert "sequence gap" in str(ex)


def test_first_entry_with_prior_rejects():
    e0 = _entry(
        0,
        "vote-aaa",
        "dossier-111",
        [],
        "2026-12-04T21:00:00Z",
        prior="should-not-exist",
    )
    try:
        RatificationDossierChainIndex(entries=[e0])
        assert False, "should have raised"
    except DossierChainError as ex:
        assert "first entry" in str(ex)


def test_deterministic_tip_across_rebuilds():
    entries = [
        _entry(0, "vote-aaa", "dossier-111", ["clearance"], "2026-12-04T21:00:00Z"),
        _entry(
            1,
            "vote-bbb",
            "dossier-222",
            ["scar_gate"],
            "2026-12-04T22:00:00Z",
            prior=None,
        ),
    ]
    # fix prior on second
    e0 = entries[0]
    e1 = _entry(
        1,
        "vote-bbb",
        "dossier-222",
        ["scar_gate"],
        "2026-12-04T22:00:00Z",
        prior=e0.canonical_hash(),
    )
    idx1 = RatificationDossierChainIndex(entries=[e0, e1])
    idx2 = RatificationDossierChainIndex(entries=[e0, e1])
    assert idx1.reading().chain_tip_hash == idx2.reading().chain_tip_hash
    assert (
        idx1.reading().reading_order_hash
        == idx2.reading().reading_order_hash
    )


def test_verifier_rejects_tampered_reading():
    e0 = _entry(0, "vote-aaa", "dossier-111", [], "2026-12-04T21:00:00Z")
    idx = RatificationDossierChainIndex(entries=[e0])
    reading = idx.reading()
    tampered = DossierChainReading(
        entries=reading.entries,
        chain_tip_hash="tampered",
        total_dossiers=reading.total_dossiers,
        total_appendices=reading.total_appendices,
        reading_order_hash=reading.reading_order_hash,
    )
    assert not DossierChainIndexVerifier.verify(idx, tampered)


def test_markdown_no_script_tags():
    e0 = _entry(0, "vote-aaa", "dossier-111", ["clearance", "memory_floor"], "2026-12-04T21:00:00Z")
    idx = RatificationDossierChainIndex(entries=[e0])
    md = idx.render_markdown()
    assert "<script" not in md
    assert "vote-aaa"[:8] in md
    assert "clearance" in md
    assert "memory_floor" in md
    assert "mesh-genesis" in md


def test_appendix_count_mismatch_rejects():
    try:
        DossierEntry(
            sequence=0,
            vote_record_hash="vote-aaa",
            dossier_hash="dossier-111",
            appendix_count=2,
            appendix_types=("clearance",),  # mismatch
            sealed_at="2026-12-04T21:00:00Z",
        )
        assert False, "should have raised"
    except DossierChainError as ex:
        assert "appendix_count" in str(ex)


def test_to_dict_round_trip():
    e0 = _entry(0, "vote-aaa", "dossier-111", ["clearance"], "2026-12-04T21:00:00Z")
    idx = RatificationDossierChainIndex(entries=[e0])
    d = idx.reading().to_dict()
    assert d["total_dossiers"] == 1
    assert d["entries"][0]["sequence"] == 0
    assert d["entries"][0]["appendix_types"] == ["clearance"]
    assert "entry_hash" in d["entries"][0]
