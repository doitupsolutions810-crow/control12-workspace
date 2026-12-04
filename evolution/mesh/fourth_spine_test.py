import hashlib
import json
import pytest

from fourth_spine import (
    FourthSpine,
    FourthSpineEntry,
    FourthSpineEntryType,
    FourthSpineError,
    FourthSpineVerifier,
)


def _entry(seq, etype, eid, rh, mid, prior, ts="2026-12-04T20:00:00Z"):
    return FourthSpineEntry(
        entry_id=eid,
        entry_type=etype,
        receipt_hash=rh,
        mesh_id=mid,
        sealed_at=ts,
        prior_entry_hash=prior,
        sequence=seq,
    )


def test_empty_spine_tip_is_genesis():
    spine = FourthSpine()
    assert spine.tip_hash == FourthSpine.GENESIS_HASH
    assert spine.verify() is True


def test_first_entry_must_point_to_genesis():
    spine = FourthSpine()
    e = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", "wrong")
    with pytest.raises(FourthSpineError, match="mesh-genesis"):
        spine.append(e)


def test_clean_two_entry_chain():
    spine = FourthSpine()
    e1 = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    spine.append(e1)
    e2 = _entry(1, FourthSpineEntryType.REINSTATEMENT, "e2", "rh2", "mesh-a", e1.entry_hash)
    spine.append(e2)
    assert spine.tip_hash == e2.entry_hash
    assert spine.verify() is True


def test_broken_prior_hash_rejected():
    spine = FourthSpine()
    e1 = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    spine.append(e1)
    e2 = _entry(1, FourthSpineEntryType.REINSTATEMENT, "e2", "rh2", "mesh-a", "tampered")
    with pytest.raises(FourthSpineError, match="prior_entry_hash"):
        spine.append(e2)


def test_sequence_gap_rejected():
    spine = FourthSpine()
    e1 = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    spine.append(e1)
    e2 = _entry(2, FourthSpineEntryType.REINSTATEMENT, "e2", "rh2", "mesh-a", e1.entry_hash)
    with pytest.raises(FourthSpineError, match="sequence gap"):
        spine.append(e2)


def test_duplicate_entry_id_rejected():
    spine = FourthSpine()
    e1 = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    spine.append(e1)
    e2 = _entry(1, FourthSpineEntryType.REINSTATEMENT, "e1", "rh2", "mesh-a", e1.entry_hash)
    with pytest.raises(FourthSpineError, match="duplicate entry_id"):
        spine.append(e2)


def test_duplicate_receipt_hash_rejected():
    spine = FourthSpine()
    e1 = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    spine.append(e1)
    e2 = _entry(1, FourthSpineEntryType.REINSTATEMENT, "e2", "rh1", "mesh-a", e1.entry_hash)
    with pytest.raises(FourthSpineError, match="duplicate receipt_hash"):
        spine.append(e2)


def test_deterministic_entry_hash():
    a = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    b = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    assert a.entry_hash == b.entry_hash


def test_hash_diverges_on_receipt_change():
    a = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    b = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh2", "mesh-a", FourthSpine.GENESIS_HASH)
    assert a.entry_hash != b.entry_hash


def test_verifier_accepts_valid_chain():
    spine = FourthSpine()
    e1 = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    spine.append(e1)
    assert FourthSpineVerifier.verify(spine) is True


def test_verifier_rejects_tampered_chain():
    spine = FourthSpine()
    e1 = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    spine.append(e1)
    object.__delattr__ = lambda o, n: None
    spine._entries[0] = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "TAMPERED", "mesh-a", FourthSpine.GENESIS_HASH)
    assert FourthSpineVerifier.verify(spine) is False


def test_markdown_no_script_tags():
    spine = FourthSpine()
    e1 = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    spine.append(e1)
    md = spine.to_markdown()
    assert "<script" not in md
    assert "Fourth Spine" in md


def test_mixed_type_chain():
    spine = FourthSpine()
    e1 = _entry(0, FourthSpineEntryType.INTERDICTION, "e1", "rh1", "mesh-a", FourthSpine.GENESIS_HASH)
    spine.append(e1)
    e2 = _entry(1, FourthSpineEntryType.REINSTATEMENT, "e2", "rh2", "mesh-a", e1.entry_hash)
    spine.append(e2)
    e3 = _entry(2, FourthSpineEntryType.INTERDICTION, "e3", "rh3", "mesh-b", e2.entry_hash)
    spine.append(e3)
    assert len(spine._entries) == 3
    assert spine.verify() is True
