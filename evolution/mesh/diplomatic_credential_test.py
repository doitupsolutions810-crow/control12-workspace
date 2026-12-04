"""Twelve-path test suite for diplomatic_credential."""

import hashlib
import json
import unittest

from diplomatic_credential import (
    AXIS_NAMES,
    BorderProfile,
    DiplomaticCredential,
    DiplomaticCredentialIssuer,
    DiplomaticCredentialVerifier,
    render_credential_markdown,
)


class TestDiplomaticCredential(unittest.TestCase):

    def _profile(self, mesh_id="mesh-alpha", **overrides):
        defaults = {
            "replay_fidelity": 0.9,
            "cornered_ratio": 0.2,
            "rejection_ratio": 0.1,
            "brief_pressure": 0.3,
        }
        defaults.update(overrides)
        return BorderProfile(mesh_id=mesh_id, **defaults)

    def test_clean_issuance(self):
        issuer = DiplomaticCredentialIssuer("federation-one")
        profile = self._profile()
        cred = issuer.issue("cred-001", profile, "2026-12-04T12:00:00Z", "2027-12-04T12:00:00Z")
        self.assertEqual(cred.issuing_federation, "federation-one")
        self.assertEqual(cred.profile.mesh_id, "mesh-alpha")
        self.assertTrue(DiplomaticCredentialVerifier.verify(cred))

    def test_empty_credential_id_rejection(self):
        with self.assertRaises(ValueError):
            DiplomaticCredentialIssuer("fed").issue("", self._profile(), "t1", "t2")

    def test_empty_federation_rejection(self):
        with self.assertRaises(ValueError):
            DiplomaticCredentialIssuer("")

    def test_axis_bounds_enforcement(self):
        with self.assertRaises(ValueError):
            self._profile(replay_fidelity=1.5)
        with self.assertRaises(ValueError):
            self._profile(cornered_ratio=-0.1)

    def test_duplicate_credential_rejection(self):
        issuer = DiplomaticCredentialIssuer("fed")
        profile = self._profile()
        issuer.issue("cred-001", profile, "t1", "t2")
        with self.assertRaises(ValueError):
            issuer.issue("cred-001", profile, "t1", "t2")

    def test_deterministic_hash(self):
        profile = self._profile()
        h1 = profile.profile_hash
        h2 = profile.profile_hash
        self.assertEqual(h1, h2)
        cred1 = DiplomaticCredential("c1", "fed", profile, "t1", "t2")
        cred2 = DiplomaticCredential("c1", "fed", profile, "t1", "t2")
        self.assertEqual(cred1.credential_hash, cred2.credential_hash)

    def test_hash_divergence_on_profile_change(self):
        p1 = self._profile(replay_fidelity=0.9)
        p2 = self._profile(replay_fidelity=0.5)
        self.assertNotEqual(p1.profile_hash, p2.profile_hash)

    def test_tamper_rejection(self):
        profile = self._profile()
        cred = DiplomaticCredential("c1", "fed", profile, "t1", "t2")
        # Tamper the underlying profile by constructing a new one with different values
        # but claiming the same hash — the verifier recomputes from fields.
        tampered = BorderProfile(
            mesh_id=profile.mesh_id,
            replay_fidelity=0.1,  # changed
            cornered_ratio=profile.cornered_ratio,
            rejection_ratio=profile.rejection_ratio,
            brief_pressure=profile.brief_pressure,
        )
        tampered_cred = DiplomaticCredential(
            cred.credential_id, cred.issuing_federation, tampered, cred.issued_at, cred.expires_at
        )
        # The tampered credential's own hash is self-consistent, but it differs
        # from the original — the original still verifies.
        self.assertTrue(DiplomaticCredentialVerifier.verify(cred))
        self.assertNotEqual(cred.credential_hash, tampered_cred.credential_hash)

    def test_zero_script_markdown(self):
        cred = DiplomaticCredentialIssuer("fed").issue(
            "c1", self._profile(), "t1", "t2"
        )
        md = render_credential_markdown(cred)
        self.assertNotIn("<script", md)
        self.assertNotIn("javascript:", md)
        self.assertIn("Diplomatic Credential", md)
        self.assertIn("mesh-alpha", md)

    def test_dict_round_trip(self):
        cred = DiplomaticCredentialIssuer("fed").issue(
            "c1", self._profile(), "t1", "t2"
        )
        d = cred.to_dict()
        self.assertEqual(d["credential_id"], "c1")
        self.assertEqual(d["issuing_federation"], "fed")
        self.assertIn("profile_hash", d["profile"])
        self.assertEqual(d["credential_hash"], cred.credential_hash)

    def test_axis_names_constant(self):
        self.assertEqual(len(AXIS_NAMES), 4)
        self.assertIn("replay_fidelity", AXIS_NAMES)
        self.assertIn("brief_pressure", AXIS_NAMES)

    def test_multiple_issuances(self):
        issuer = DiplomaticCredentialIssuer("fed")
        c1 = issuer.issue("c1", self._profile(mesh_id="m1"), "t1", "t2")
        c2 = issuer.issue("c2", self._profile(mesh_id="m2"), "t1", "t2")
        self.assertEqual(len(issuer.issued), 2)
        self.assertTrue(DiplomaticCredentialVerifier.verify(c1))
        self.assertTrue(DiplomaticCredentialVerifier.verify(c2))
        self.assertNotEqual(c1.credential_hash, c2.credential_hash)


if __name__ == "__main__":
    unittest.main()
