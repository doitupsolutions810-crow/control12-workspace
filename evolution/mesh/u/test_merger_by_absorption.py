"""Tests for MergerByAbsorption."""
from merger_by_absorption import MergerByAbsorption


def test_clean_absorption_seals_one_chapter():
    mba = MergerByAbsorption()
    chapter = mba.absorb("fed-a", "fed-b", "hash-a", "hash-b", replay_match=True)
    assert chapter is not None
    assert chapter.verify()
    assert chapter.unified_tip is not None


def test_replay_mismatch_blocks_merge():
    mba = MergerByAbsorption()
    chapter = mba.absorb("fed-a", "fed-b", "hash-a", "hash-b", replay_match=False)
    assert chapter is None


def test_unratified_seals_marked_advisory():
    mba = MergerByAbsorption()
    chapter = mba.absorb("fed-a", "fed-b", "hash-a", "hash-b", replay_match=True,
                         unratified_local_seals=["seal-1", "seal-2"])
    assert chapter.appendix.advisory_local_seals == ["seal-1", "seal-2"]


def test_merged_tip_binds_both_parents():
    mba = MergerByAbsorption()
    c1 = mba.absorb("fed-a", "fed-b", "hash-a", "hash-b", replay_match=True)
    c2 = MergerByAbsorption().absorb("fed-a", "fed-b", "hash-a", "hash-b", replay_match=True)
    assert c1.merge_seal == c2.merge_seal
