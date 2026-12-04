import hashlib
import json
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple


class PollingError(Exception):
    pass


class AttestationReceiptError(Exception):
    pass


class DuplicatePollError(Exception):
    pass


class PollIntervalError(Exception):
    pass


@dataclass(frozen=True)
class PollSchedule:
    mesh_id: str
    endpoint: str
    interval_seconds: int
    anchor_hash: str

    def __post_init__(self):
        if not self.mesh_id:
            raise PollingError("mesh_id must be non-empty")
        if not self.endpoint.startswith("https://"):
            raise PollingError("endpoint must be an https URL")
        if self.interval_seconds < 60:
            raise PollIntervalError("interval must be at least 60 seconds")
        if len(self.anchor_hash) != 64 or any(
            c not in "0123456789abcdef" for c in self.anchor_hash
        ):
            raise PollingError("anchor_hash must be 64 hex chars")

    @property
    def schedule_hash(self) -> str:
        payload = {
            "mesh_id": self.mesh_id,
            "endpoint": self.endpoint,
            "interval_seconds": self.interval_seconds,
            "anchor_hash": self.anchor_hash,
        }
        return hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()


@dataclass(frozen=True)
class PollResponse:
    mesh_id: str
    anchor_hash: str
    dossier_tip: str
    chapter_hash: str
    verification_status: str
    polled_at: str
    response_hash: str

    def __post_init__(self):
        if not self.mesh_id:
            raise PollingError("mesh_id must be non-empty")
        if self.verification_status not in ("valid", "invalid", "unverifiable"):
            raise PollingError(
                "verification_status must be valid, invalid, or unverifiable"
            )
        expected = hashlib.sha256(
            json.dumps(
                {
                    "mesh_id": self.mesh_id,
                    "anchor_hash": self.anchor_hash,
                    "dossier_tip": self.dossier_tip,
                    "chapter_hash": self.chapter_hash,
                    "verification_status": self.verification_status,
                    "polled_at": self.polled_at,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        if selfRESPONSE_hash != expected:
            raise PollingError("response_hash does not match payload")

    @property
    def RESPONSE_hash(self) -> str:
        return selfRESPONSE_hash
