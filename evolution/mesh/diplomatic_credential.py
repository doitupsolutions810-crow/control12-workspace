"""Diplomatic credential: the federation's four-axis border profile issued as a sealed standing document.

A mesh presenting its border profile to an allied chamber carries replay fidelity,
cornered ratio, rejection ratio, and brief-pressure in one signed artifact —
the way a passport carries nationality, except this document carries the
collective's measured opinion of constitutional character.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any


AXIS_NAMES = ("replay_fidelity", "cornered_ratio", "rejection_ratio", "brief_pressure")


@dataclass(frozen=True)
class BorderProfile:
    """Four-axis trust reading for a single mesh."""

    mesh_id: str
    replay_fidelity: float
    cornered_ratio: float
    rejection_ratio: float
    brief_pressure: float

    def __post_init__(self) -> None:
        if not self.mesh_id:
            raise ValueError("mesh_id must be non-empty")
        for axis in AXIS_NAMES:
            value = getattr(self, axis)
            if not (0.0 <= value <= 1.0):
                raise ValueError(f"{axis} out of bounds: {value}")

    @property
    def profile_hash(self) -> str:
        payload = {
            "mesh_id": self.mesh_id,
            "replay_fidelity": self.replay_fidelity,
            "cornered_ratio": self.cornered_ratio,
            "rejection_ratio": self.rejection_ratio,
            "brief_pressure": self.brief_pressure,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()


@dataclass(frozen=True)
class DiplomaticCredential:
    """Sealed standing document binding a border profile to an issuing federation."""

    credential_id: str
    issuing_federation: str
    profile: BorderProfile
    issued_at: str
    expires_at: str

    def __post_init__(self) -> None:
        if not self.credential_id:
            raise ValueError("credential_id must be non-empty")
        if not self.issuing_federation:
            raise ValueError("issuing_federation must be non-empty")
        if not self.issued_at:
            raise ValueError("issued_at must be non-empty")
        if not self.expires_at:
            raise ValueError("expires_at must be non-empty")

    @property
    def credential_hash(self) -> str:
        payload = {
            "credential_id": self.credential_id,
            "issuing_federation": self.issuing_federation,
            "profile_hash": self.profile.profile_hash,
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        return {
            "credential_id": self.credential_id,
            "issuing_federation": self.issuing_federation,
            "profile": {
                "mesh_id": self.profile.mesh_id,
                "replay_fidelity": self.profile.replay_fidelity,
                "cornered_ratio": self.profile.cornered_ratio,
                "rejection_ratio": self.profile.rejection_ratio,
                "brief_pressure": self.profile.brief_pressure,
                "profile_hash": self.profile.profile_hash,
            },
            "issued_at": self.issued_at,
            "expires_at": self.expires_at,
            "credential_hash": self.credential_hash,
        }


class DiplomaticCredentialIssuer:
    """Issues sealed diplomatic credentials from border profiles."""

    def __init__(self, issuing_federation: str) -> None:
        if not issuing_federation:
            raise ValueError("issuing_federation must be non-empty")
        self.issuing_federation = issuing_federation
        self._issued: list[DiplomaticCredential] = []

    def issue(
        self,
        credential_id: str,
        profile: BorderProfile,
        issued_at: str,
        expires_at: str,
    ) -> DiplomaticCredential:
        if any(c.credential_id == credential_id for c in self._issued):
            raise ValueError(f"duplicate credential_id: {credential_id}")
        cred = DiplomaticCredential(
            credential_id=credential_id,
            issuing_federation=self.issuing_federation,
            profile=profile,
            issued_at=issued_at,
            expires_at=expires_at,
        )
        self._issued.append(cred)
        return cred

    @property
    def issued(self) -> tuple[DiplomaticCredential, ...]:
        return tuple(self._issued)


class DiplomaticCredentialVerifier:
    """Verifies diplomatic credential integrity."""

    @staticmethod
    def verify(credential: DiplomaticCredential) -> bool:
        try:
            recomputed = hashlib.sha256(
                json.dumps(
                    {
                        "credential_id": credential.credential_id,
                        "issuing_federation": credential.issuing_federation,
                        "profile_hash": credential.profile.profile_hash,
                        "issued_at": credential.issued_at,
                        "expires_at": credential.expires_at,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
            return recomputed == credential.credential_hash
        except Exception:
            return False


def render_credential_markdown(credential: DiplomaticCredential) -> str:
    """Zero-JavaScript markdown rendering of a diplomatic credential."""
    lines = [
        f"# Diplomatic Credential: {credential.credential_id}",
        "",
        f"**Issuing Federation:** {credential.issuing_federation}",
        f"**Issued:** {credential.issued_at}",
        f"**Expires:** {credential.expires_at}",
        "",
        "## Border Profile",
        "",
        f"- Mesh ID: `{credential.profile.mesh_id}`",
        f"- Replay Fidelity: {credential.profile.replay_fidelity:.3f}",
        f"- Cornered Ratio: {credential.profile.cornered_ratio:.3f}",
        f"- Rejection Ratio: {credential.profile.rejection_ratio:.3f}",
        f"- Brief Pressure: {credential.profile.brief_pressure:.3f}",
        "",
        f"**Profile Hash:** `{credential.profile.profile_hash[:16]}...`",
        f"**Credential Hash:** `{credential.credential_hash[:16]}...`",
    ]
    return "\n".join(lines)
