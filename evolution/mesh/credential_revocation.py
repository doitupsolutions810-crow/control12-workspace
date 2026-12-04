import hashlib
import json
from dataclasses import dataclass, field
from typing import Optional


class RevocationError(Exception):
    pass


class RevokedCredentialError(RevocationError):
    pass


class ExpiredCredentialError(RevocationError):
    pass


class SupersededCredentialError(RevocationError):
    pass


@dataclass(frozen=True)
class RevocationSeal:
    credential_id: str
    issuing_federation: str
    reason_code: str
    revoked_at: str
    original_credential_hash: str
    seal_hash: str = field(default="", compare=False)

    def __post_init__(self):
        if not self.credential_id:
            raise RevocationError("credential_id must be non-empty")
        if not self.issuing_federation:
            raise RevocationError("issuing_federation must be non-empty")
        if not self.reason_code:
            raise RevocationError("reason_code must be non-empty")
        if not self.revoked_at:
            raise RevocationError("revoked_at must be non-empty")
        if not self.original_credential_hash:
            raise RevocationError("original_credential_hash must be non-empty")
        object.__setattr__(self, "seal_hash", self._compute_hash())

    def _compute_hash(self) -> str:
        payload = {
            "credential_id": self.credential_id,
            "issuing_federation": self.issuing_federation,
            "reason_code": self.reason_code,
            "revoked_at": self.revoked_at,
            "original_credential_hash": self.original_credential_hash,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def to_dict(self) -> dict:
        return {
            "credential_id": self.credential_id,
            "issuing_federation": self.issuing_federation,
            "reason_code": self.reason_code,
            "revoked_at": self.revoked_at,
            "original_credential_hash": self.original_credential_hash,
            "seal_hash": self.seal_hash,
        }

    @staticmethod
    def from_dict(data: dict) -> "RevocationSeal":
        return RevocationSeal(
            credential_id=data["credential_id"],
            issuing_federation=data["issuing_federation"],
            reason_code=data["reason_code"],
            revoked_at=data["revoked_at"],
            original_credential_hash=data["original_credential_hash"],
        )


@dataclass(frozen=True)
class PresentedCredential:
    credential_id: str
    issuing_federation: str
    issued_at: str
    expires_at: str
    profile_hash: str
    credential_hash: str = field(default="", compare=False)
    superseded_by: Optional[str] = None

    def __post_init__(self):
        if not self.credential_id:
            raise RevocationError("credential_id must be non-empty")
        if not self.issuing_federation:
            raise RevocationError("issuing_federation must be non-empty")
        object.__setattr__(self, "credential_hash", self._compute_hash())

    def _compute_hash(self) -> str:
        payload = {
            "credential_id": self.credential_id,
            "issuing_federation": self.issuing_federation,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "profile_hash": self.profile_hash,
            "superseded_by": self.superseded_by,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def to_dict(self) -> dict:
        return {
            "credential_id": self.credential_id,
            "issuing_federation": self.issuing_federation,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "profile_hash": self.profile_hash,
            "credential_hash": self.credential_hash,
            "superseded_by": self.superseded_by,
        }


class RevocationIndex:
    def __init__(self):
        self._seals: dict[str, RevocationSeal] = []
        self._seals = []

    def add(self, seal: RevocationSeal) -> None:
        for existing in self._seals:
            if existing.credential_id == seal.credential_id and existing.issuing_federation == seal.issuing_federation:
                raise RevocationError("duplicate revocation seal for credential")
        self._seals.append(seal)

    def is_revoked(self, credential_id: str, issuing_federation: str) -> bool:
        return any(
            s.credential_id == credential_id and s.issuing_federation == issuing_federation
            for s in self._seals
        )

    def get_seal(self, credential_id: str, issuing_federation: str) -> Optional[RevocationSeal]:
        for s in self._seals:
            if s.credential_id == credential_id and s.issuing_federation == issuing_federation:
                return s
        return None

    def seal(self) -> str:
        payload = [s.to_dict() for s in self._seals]
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()

    def to_dict(self) -> dict:
        return {"seals": [s.to_dict() for s in self._seals], "index_hash": self.seal()}


class CredentialVerificationGate:
    def __init__(self, revocation_index: RevocationIndex, current_time: str):
        self._index = revocation_index
        self._current_time = current_time

    def verify(self, credential: PresentedCredential) -> str:
        if credential.superseded_by is not None:
            raise SupersededCredentialError(
                f"credential {credential.credential_id} superseded by {credential.superseded_by}"
            )
        if credential.expires_at < self._current_time:
            raise ExpiredCredentialError(
                f"credential {credential.credential_id} expired at {credential.expires_at}"
            )
        if self._index.is_revoked(credential.credential_id, credential.issuing_federation):
            seal = self._index.get_seal(credential.credential_id, credential.issuing_federation)
            raise RevokedCredentialError(
                f"credential {credential.credential_id} revoked: {seal.reason_code} at {seal.revoked_at}"
            )
        return "valid"


class RevocationMarkdownRenderer:
    @staticmethod
    def render(index: RevocationIndex) -> str:
        lines = ["# Credential Revocation Index", "", "| Credential ID | Federation | Reason | Revoked At | Seal Hash |", "|---|---|---|---|---|"]
        for s in index._seals:
            lines.append(
                f"| {s.credential_id} | {s.issuing_federation} | {s.reason_code} | {s.revoked_at} | {s.seal_hash[:12]}... |"
            )
        if not index._seals:
            lines.append("| (empty) | | | | |")
        lines.append("")
        lines.append(f"Index hash: {index.seal()}")
        return "\n".join(lines)
