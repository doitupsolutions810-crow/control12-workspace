import hashlib
import json
import pytest

from credential_revocation import (
    RevocationSeal,
    PresentedCredential,
    RevocationIndex,
    CredentialVerificationGate,
    RevocationMarkdownRenderer,
    RevokedCredentialError,
    ExpiredCredentialError,
    SupersededCredentialError,
    RevocationError,
)


NOW = "2026-12-04T21:00:00Z"


def _cred(cid="cred-1", fed="fed-a", issued="2026-11-01T00:00:00Z", expires="2027-01-01T00:00:00Z", profile="phash", superseded=None):
    return PresentedCredential(
        credential_id=cid,
        issuing_federation=fed,
        issued_at=issued,
        expires_at=expires,
        profile_hash=profile,
        superseded_by=superseded,
    )


def _seal(cid="cred-1", fed="fed-a", reason="axis_degradation", revoked_at="2026-12-03T00:00:00Z", och="ochash"):
    return RevocationSeal(
        credential_id=cid,
        issuing_federation=fed,
        reason_code=reason,
        revoked_at=revoked_at,
        original_credential_hash=och,
    )


class TestRevocationSeal:
    def test_clean_seal(self):
        s = _seal()
        assert s.seal_hash == s._compute_hash()
        assert len(s.seal_hash) == 64

    def test_empty_credential_id_rejects(self):
        with pytest.raises(RevocationError):
            _seal(cid="")

    def test_empty_federation_rejects(self):
        with pytest.raises(RevocationError):
            _seal(fed="")

    def test_deterministic_hash(self):
        a, b = _seal(), _seal()
        assert a.seal_hash == b.seal_hash

    def test_hash_diverges_on_reason_change(self):
        a, b = _seal(), _seal(reason="compromise")
        assert a.seal_hash != b.seal_hash

    def test_dict_round_trip(self):
        s = _seal()
        restored = RevocationSeal.from_dict(s.to_dict())
        assert restored.seal_hash == s.seal_hash


class TestRevocationIndex:
    def test_add_and_check(self):
        idx = RevocationIndex()
        idx.add(_seal())
        assert idx.is_revoked("cred-1", "fed-a")
        assert not idx.is_revoked("cred-2", "fed-a")

    def test_duplicate_seal_rejects(self):
        idx = RevocationIndex()
        idx.add(_seal())
        with pytest.raises(RevocationError):
            idx.add(_seal())

    def test_get_seal(self):
        idx = RevocationIndex()
        idx.add(_seal())
        s = idx.get_seal("cred-1", "fed-a")
        assert s.reason_code == "axis_degradation"

    def test_index_seal_deterministic(self):
        idx1, idx2 = RevocationIndex(), RevocationIndex()
        idx1.add(_seal(cid="c1")), idx2.add(_seal(cid="c1"))
        idx1.add(_seal(cid="c2", fed="fed-b")), idx2.add(_seal(cid="c2", fed="fed-b"))
        assert idx1.seal() == idx2.seal()

    def test_empty_index_seal(self):
        idx = RevocationIndex()
        assert len(idx.seal()) == 64


class TestCredentialVerificationGate:
    def test_valid_credential(self):
        idx = RevocationIndex()
        gate = CredentialVerificationGate(idx, NOW)
        assert gate.verify(_cred()) == "valid"

    def test_expired_credential(self):
        gate = CredentialVerificationGate(RevocationIndex(), NOW)
        with pytest.raises(ExpiredCredentialError):
            gate.verify(_cred(expires="2026-01-01T00:00:00Z"))

    def test_revoked_credential(self):
        idx = RevocationIndex()
        idx.add(_seal())
        gate = CredentialVerificationGate(idx, NOW)
        with pytest.raises(RevokedCredentialError):
            gate.verify(_cred())

    def test_superseded_credential(self):
        gate = CredentialVerificationGate(RevocationIndex(), NOW)
        with pytest.raises(SupersededCredentialError):
            gate.verify(_cred(superseded="cred-2"))

    def test_revocation_takes_precedence_over_valid(self):
        idx = RevocationIndex()
        idx.add(_seal(revoked_at="2026-12-01T00:00:00Z"))
        gate = CredentialVerificationGate(idx, NOW)
        with pytest.raises(RevokedCredentialError):
            gate.verify(_cred())


class TestMarkdownRenderer:
    def test_empty_index(self):
        md = RevocationMarkdownRenderer.render(RevocationIndex())
        assert "<script" not in md
        assert "(empty)" in md

    def test_populated_index(self):
        idx = RevocationIndex()
        idx.add(_seal())
        md = RevocationMarkdownRenderer.render(idx)
        assert "<script" not in md
        assert "cred-1" in md
        assert "axis_degradation" in md

    def test_no_javascript(self):
        idx = RevocationIndex()
        idx.add(_seal())
        md = RevocationMarkdownRenderer.render(idx)
        assert "javascript:" not in md
        assert "onerror" not in md
