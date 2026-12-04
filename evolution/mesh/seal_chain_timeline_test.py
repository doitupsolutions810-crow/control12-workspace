"""Tests for seal_chain_timeline."""

import hashlib
import json
import unittest

from seal_chain_timeline import (
    SealChainTimeline,
    SealChainTimelineVerifier,
    SealEntry,
)


def _make_seal(tag, prior, commit, root, trigger, ts, seal_hash=None):
    payload = {
        "proposed_tag": tag,
        "source_commit": commit,
        "merkle_root": root,
        "prior_tag": prior,
        "trigger": trigger,
        "sealed_at": ts,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    h = hashlib.sha256(canonical.encode()).hexdigest()
    return SealEntry(
        proposed_tag=tag,
        source_commit=commit,
        merkle_root=root,
        prior_tag=prior,
        trigger=trigger,
        sealed_at=ts,
        seal_hash=seal_hash if seal_hash is not None else h,
    )


class TestSealChainTimeline(unittest.TestCase):
    def test_first_entry_requires_mesh_genesis(self):
        e = _make_seal("v1", "not-genesis", "abc", "root", "spine", "2026-12-04T20:00:00Z")
        tl = SealChainTimeline()
        with self.assertRaises(ValueError):
            tl.append(e)

    def test_clean_two_entry_chain(self):
        e1 = _make_seal("v1", "mesh-genesis", "c1", "r1", "spine", "2026-12-04T20:00:00Z")
        e2 = _make_seal("v2", "v1", "c2", "r2", "spine", "2026-12-04T21:00:00Z", seal_hash=e1.payload_hash())
        tl = SealChainTimeline()
        tl.append(e1)
        tl.append(e2)
        self.assertEqual(len(tl.entries), 2)
        self.assertTrue(tl.verify())

    def test_broken_prior_tag_rejected(self):
        e1 = _make_seal("v1", "mesh-genesis", "c1", "r1", "spine", "2026-12-04T20:00:00Z")
        e2 = _make_seal("v2", "wrong", "c2", "r2", "spine", "2026-12-04T21:00:00Z", seal_hash=e1.payload_hash())
        tl = SealChainTimeline()
        tl.append(e1)
        with self.assertRaises(ValueError):
            tl.append(e2)

    def test_tampered_seal_hash_rejected(self):
        e1 = _make_seal("v1", "mesh-genesis", "c1", "r1", "spine", "2026-12-04T20:00:00Z")
        e2 = _make_seal("v2", "v1", "c2", "r2", "spine", "2026-12-04T21:00:00Z", seal_hash="0" * 64)
        tl = SealChainTimeline()
        tl.append(e1)
        with self.assertRaises(ValueError):
            tl.append(e2)

    def test_deterministic_tip(self):
        e1 = _make_seal("v1", "mesh-genesis", "c1", "r1", "spine", "2026-12-04T20:00:00Z")
        e2 = _make_seal("v2", "v1", "c2", "r2", "spine", "2026-12-04T21:00:00Z", seal_hash=e1.payload_hash())
        tl1 = SealChainTimeline(); tl1.append(e1); tl1.append(e2)
        tl2 = SealChainTimeline(); tl2.append(e1); tl2.append(e2)
        self.assertEqual(tl1.chain_tip(), tl2.chain_tip())

    def test_markdown_renderer_zero_js(self):
        e1 = _make_seal("v1", "mesh-genesis", "c1", "r1", "spine", "2026-12-04T20:00:00Z")
        tl = SealChainTimeline(); tl.append(e1)
        md = tl.render_markdown()
        self.assertIn("Ratification Seal Chain", md)
        self.assertIn("`v1`", md)
        self.assertIn("mesh-genesis", md)
        self.assertNotIn("<script", md)

    def test_verifier_accepts_valid_chain(self):
        e1 = _make_seal("v1", "mesh-genesis", "c1", "r1", "spine", "2026-12-04T20:00:00Z")
        raw = [{
            "proposed_tag": e1.proposed_tag,
            "source_commit": e1.source_commit,
            "merkle_root": e1.merkle_root,
            "prior_tag": e1.prior_tag,
            "trigger": e1.trigger,
            "sealed_at": e1.sealed_at,
            "seal_hash": e1.seal_hash,
        }]
        self.assertTrue(SealChainTimelineVerifier.is_valid(raw))

    def test_verifier_rejects_tampered(self):
        e1 = _make_seal("v1", "mesh-genesis", "c1", "r1", "spine", "2026-12-04T20:00:00Z")
        raw = [{
            "proposed_tag": e1.proposed_tag,
            "source_commit": e1.source_commit,
            "merkle_root": "TAMPERED",
            "prior_tag": e1.prior_tag,
            "trigger": e1.trigger,
            "sealed_at": e1.sealed_at,
            "seal_hash": e1.seal_hash,
        }]
        self.assertFalse(SealChainTimelineVerifier.is_valid(raw))

    def test_empty_timeline_safe(self):
        tl = SealChainTimeline()
        self.assertEqual(tl.chain_tip(), "")
        self.assertTrue(tl.verify())
        self.assertEqual(tl.render_markdown().count("|"), 2)  # header + separator only


if __name__ == "__main__":
    unittest.main()
