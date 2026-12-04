"""Twelve-path test suite for brief_dossier_link."""

import hashlib
import json
import pytest

from brief_dossier_link import (
    BriefDossierChain,
    BriefDossierEntry,
    BriefDossierLinkError,
    BriefDossierLinkVerifier,
)


def _entry(eid, brief, election, tip, prior, sealed):
    return BriefDossierEntry(
        entry_id=eid,
        brief_hash=brief,
        election_id=election,
        dossier_chain_tip=tip,
        prior_entry_hash=prior,
        sealed_at=sealed,
    )


class TestBriefDossierLink:
    def test_empty_chain_safety(self):
        chain = BriefDossierChain()
        assert chain.tip_hash is None
        assert chain.chain_length == 0
        assert chain.verify() is True
        assert "Brief-Dossier Chain" in chain.to_markdown()

    def test_single_entry_mesh_genesis(self):
        e = _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z")
        chain = BriefDossierChain()
        chain.append(e)
        assert chain.chain_length == 1
        assert chain.tip_hash == e.entry_hash
        assert chain.verify() is True

    def test_two_entry_chaining(self):
        e1 = _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z")
        e2 = _entry("e2", "bh2", "el2", "tip2", e1.entry_hash, "2026-12-04T22:00:00Z")
        chain = BriefDossierChain([e1])
        chain.append(e2)
        assert chain.chain_length == 2
        assert chain.tip_hash == e2.entry_hash
        assert chain.verify() is True

    def test_broken_prior_hash_rejection(self):
        e1 = _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z")
        e2 = _entry("e2", "bh2", "el2", "tip2", "wrong-prior", "2026-12-04T22:00:00Z")
        chain = BriefDossierChain([e1])
        with pytest.raises(BriefDossierLinkError, match="prior_entry_hash mismatch"):
            chain.append(e2)

    def test_first_entry_with_prior_rejection(self):
        e = _entry("e1", "bh1", "el1", "tip1", "should-be-none", "2026-12-04T21:00:00Z")
        chain = BriefDossierChain()
        with pytest.raises(BriefDossierLinkError, match="mesh-genesis"):
            chain.append(e)

    def test_duplicate_entry_id_rejection(self):
        e1 = _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z")
        e2 = _entry("e1", "bh2", "el2", "tip2", e1.entry_hash, "2026-12-04T22:00:00Z")
        chain = BriefDossierChain([e1])
        with pytest.raises(BriefDossierLinkError, match="duplicate entry_id"):
            chain.append(e2)

    def test_duplicate_brief_hash_rejection(self):
        e1 = _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z")
        e2 = _entry("e2", "bh1", "el2", "tip2", e1.entry_hash, "2026-12-04T22:00:00Z")
        chain = BriefDossierChain([e1])
        with pytest.raises(BriefDossierLinkError, match="duplicate brief_hash"):
            chain.append(e2)

    def test_deterministic_tip(self):
        entries = [
            _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z"),
            _entry("e2", "bh2", "el2", "tip2", None, "2026-12-04T22:00:00Z"),  # prior set below
        ]
        # fix prior on e2
        e2 = _entry("e2", "bh2", "el2", "tip2", entries[0].entry_hash, "2026-12-04T22:00:00Z")
        c1 = BriefDossierChain([entries[0], e2])
        c2 = BriefDossierChain([entries[0], e2])
        assert c1.tip_hash == c2.tip_hash

    def test_verifier_accepts_valid_chain(self):
        e1 = _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z")
        e2 = _entry("e2", "bh2", "el2", "tip2", e1.entry_hash, "2026-12-04T22:00:00Z")
        chain = BriefDossierChain([e1, e2])
        assert BriefDossierLinkVerifier.verify(chain) is True

    def test_verifier_rejects_tampering(self):
        e1 = _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z")
        # tamper: change sealed_at after hash computation by rebuilding with different field
        e2 = _entry("e2", "bh2", "el2", "tip2", e1.entry_hash, "2026-12-04T22:00:00Z")
        chain = BriefDossierChain([e1, e2])
        # mutate the frozen dataclass via object.__dict__ to simulate tampering
        object.__dict__(e2)["sealed_at"] = "TAMPERED"
        assert BriefDossierLinkVerifier.verify(chain) is False

    def test_zero_script_markdown(self):
        e1 = _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z")
        chain = BriefDossierChain([e1])
        md = chain.to_markdown()
        assert "<script" not in md
        assert "mesh-genesis" in md

    def test_dict_round_trip(self):
        e1 = _entry("e1", "bh1", "el1", "tip1", None, "2026-12-04T21:00:00Z")
        d = e1.to_dict()
        assert d["entry_id"] == "e1"
        assert d["prior_entry_hash"] is None
        assert "entry_hash" in d
        # round-trip
        e2 = BriefDossierEntry(**{k: d[k] for k in ["entry_id", "brief_hash", "election_id", "dossier_chain_tip", "prior_entry_hash", "sealed_at"]})
        assert e2.entry_hash == e1.entry_hash
