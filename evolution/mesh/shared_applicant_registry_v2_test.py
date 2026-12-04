"""Twelve-path test suite for the four-axis shared applicant registry."""

import hashlib
import json
import os
import sys
import unittest

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from shared_applicant_registry_v2 import (  # type: ignore
    DuplicateFederationEntry,
    EmptyApplicantId,
    EmptyFederationId,
    FourAxisTrustEntry,
    InvalidAxisBounds,
    RegistryVerifier,
    SharedApplicantRegistryV2,
)


def _entry(applicant, federation, replay=1.0, cornered=0.0, rejection=0.0, pressure=0.0):
    return FourAxisTrustEntry(
        applicant_id=applicant,
        federation_id=federation,
        replay_fidelity=replay,
        cornered_ratio=cornered,
        rejection_ratio=rejection,
        brief_pressure=pressure,
    )


class TestFourAxisRegistry(unittest.TestCase):
    def test_multi_federation_aggregation(self):
        reg = SharedApplicantRegistryV2()
        reg.add(_entry("mesh-a", "fed-1", replay=0.9, cornered=0.1, rejection=0.2, pressure=0.3))
        reg.add(_entry("mesh-a", "fed-2", replay=0.8, cornered=0.2, rejection=0.1, pressure=0.4))
        profile = reg.get_profile("mesh-a")
        self.assertEqual(profile.federation_count, 2)
        self.assertAlmostEqual(profile.replay_fidelity_stats["mean"], 0.85)
        self.assertAlmostEqual(profile.cornered_ratio_stats["mean"], 0.15)
        self.assertAlmostEqual(profile.rejection_ratio_stats["mean"], 0.15)
        self.assertAlmostEqual(profile.brief_pressure_stats["mean"], 0.35)
        # composite per entry: 0.9*0.9*0.8*0.7 = 0.4536; 0.8*0.8*0.9*0.6 = 0.3456
        expected = (0.4536 + 0.3456) / 2
        self.assertAlmostEqual(profile.composite_trust, expected, places=6)

    def test_single_federation_profile(self):
        reg = SharedApplicantRegistryV2()
        reg.add(_entry("mesh-b", "fed-1", replay=0.7, cornered=0.3, rejection=0.1, pressure=0.2))
        profile = reg.get_profile("mesh-b")
        self.assertEqual(profile.federation_count, 1)
        self.assertAlmostEqual(profile.composite_trust, 0.7 * 0.7 * 0.9 * 0.8, places=6)

    def test_elevated_pressure_flag(self):
        reg = SharedApplicantRegistryV2()
        reg.add(_entry("mesh-c", "fed-1", pressure=0.6))
        reg.add(_entry("mesh-c", "fed-2", pressure=0.7))
        profile = reg.get_profile("mesh-c")
        self.assertTrue(profile.elevated_pressure)
        reg2 = SharedApplicantRegistryV2()
        reg2.add(_entry("mesh-d", "fed-1", pressure=0.4))
        reg2.add(_entry("mesh-d", "fed-2", pressure=0.3))
        self.assertFalse(reg2.get_profile("mesh-d").elevated_pressure)

    def test_deterministic_hash_across_order(self):
        e1 = _entry("mesh-e", "fed-1", replay=0.5, cornered=0.1, rejection=0.2, pressure=0.3)
        e2 = _entry("mesh-e", "fed-2", replay=0.6, cornered=0.2, rejection=0.1, pressure=0.4)
        reg_a = SharedApplicantRegistryV2()
        reg_a.add(e1)
        reg_a.add(e2)
        reg_b = SharedApplicantRegistryV2()
        reg_b.add(e2)
        reg_b.add(e1)
        self.assertEqual(reg_a.registry_hash, reg_b.registry_hash)
        self.assertEqual(reg_a.get_profile("mesh-e").profile_hash,
                         reg_b.get_profile("mesh-e").profile_hash)

    def test_duplicate_pair_rejection(self):
        reg = SharedApplicantRegistryV2()
        reg.add(_entry("mesh-f", "fed-1"))
        with self.assertRaises(DuplicateFederationEntry):
            reg.add(_entry("mesh-f", "fed-1", replay=0.5))

    def test_verifier_acceptance(self):
        reg = SharedApplicantRegistryV2()
        reg.add(_entry("mesh-g", "fed-1", replay=0.9, pressure=0.1))
        profile = reg.get_profile("mesh-g")
        entry = reg._entries[("mesh-g", "fed-1")]
        self.assertTrue(RegistryVerifier.verify_entry(entry, entry.entry_hash))
        self.assertTrue(RegistryVerifier.verify_profile(profile, profile.profile_hash))
        self.assertTrue(RegistryVerifier.verify_registry(reg, reg.registry_hash))

    def test_tamper_detection(self):
        entry = _entry("mesh-h", "fed-1", replay=0.8)
        good = entry.entry_hash
        tampered = FourAxisTrustEntry(
            applicant_id=entry.applicant_id,
            federation_id=entry.federation_id,
            replay_fidelity=0.3,
            cornered_ratio=entry.cornered_ratio,
            rejection_ratio=entry.rejection_ratio,
            brief_pressure=entry.brief_pressure,
        )
        self.assertNotEqual(tampered.entry_hash, good)
        self.assertFalse(RegistryVerifier.verify_entry(entry, tampered.entry_hash))

    def test_zero_script_markdown(self):
        reg = SharedApplicantRegistryV2()
        reg.add(_entry("mesh-i", "fed-1", replay=0.9, pressure=0.2))
        md = reg.to_dict()
        blob = json.dumps(md)
        self.assertNotIn("<script", blob.lower())
        self.assertIn("brief_pressure", blob)

    def test_empty_registry_safety(self):
        reg = SharedApplicantRegistryV2()
        self.assertEqual(reg.applicant_count, 0)
        self.assertEqual(reg.entry_count, 0)
        profile = reg.get_profile("nobody")
        self.assertEqual(profile.federation_count, 0)
        self.assertEqual(profile.composite_trust, 0.0)
        self.assertFalse(profile.elevated_pressure)

    def test_unknown_applicant_handling(self):
        reg = SharedApplicantRegistryV2()
        reg.add(_entry("mesh-j", "fed-1"))
        profile = reg.get_profile("mesh-unknown")
        self.assertEqual(profile.federation_count, 0)
        self.assertEqual(profile.composite_trust, 0.0)

    def test_bounds_enforcement(self):
        with self.assertRaises(InvalidAxisBounds):
            _entry("mesh-k", "fed-1", replay=1.5)
        with self.assertRaises(InvalidAxisBounds):
            _entry("mesh-k", "fed-1", cornered=-0.1)
        with self.assertRaises(InvalidAxisBounds):
            _entry("mesh-k", "fed-1", rejection=2.0)
        with self.assertRaises(InvalidAxisBounds):
            _entry("mesh-k", "fed-1", pressure=-0.01)

    def test_hash_binding(self):
        entry = _entry("mesh-l", "fed-1", replay=0.75, cornered=0.25, rejection=0.1, pressure=0.15)
        d = entry.to_dict()
        recomputed = hashlib.sha256(
            json.dumps(
                {
                    "applicant_id": d["applicant_id"],
                    "federation_id": d["federation_id"],
                    "replay_fidelity": d["replay_fidelity"],
                    "cornered_ratio": d["cornered_ratio"],
                    "rejection_ratio": d["rejection_ratio"],
                    "brief_pressure": d["brief_pressure"],
                },
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        self.assertEqual(d["entry_hash"], recomputed)


if __name__ == "__main__":
    unittest.main()
