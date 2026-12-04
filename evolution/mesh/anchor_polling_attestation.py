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
        return hashlib.sha256(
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


@dataclass(frozen=True)
class AttestationReceipt:
    mesh_id: str
    anchor_hash: str
    dossier_tip: str
    chapter_hash: str
    verification_status: str
    polled_at: str
    witness_mesh: str
    receipt_hash: str

    def __post_init__(self):
        if not self.witness_mesh:
            raise AttestationReceiptError("witness_mesh must be non-empty")
        expected = hashlib.sha256(
            json.dumps(
                {
                    "mesh_id": self.mesh_id,
                    "anchor_hash": self.anchor_hash,
                    "dossier_tip": self.dossier_tip,
                    "chapter_hash": self.chapter_hash,
                    "verification_status": self.verification_status,
                    "polled_at": self.polled_at,
                    "witness_mesh": self.witness_mesh,
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        if self.receipt_hash != expected:
            raise AttestationReceiptError("receipt_hash does not match payload")

    @property
    def RESPONSE_hash(self) -> str:
        return self.receipt_hash

    @staticmethod
    def from_response(response: PollResponse, witness_mesh: str) -> "AttestationReceipt":
        payload = {
            "mesh_id": response.mesh_id,
            "anchor_hash": response.anchor_hash,
            "dossier_tip": response.dossier_tip,
            "chapter_hash": response.chapter_hash,
            "verification_status": response.verification_status,
            "polled_at": response.polled_at,
            "witness_mesh": witness_mesh,
        }
        receipt_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()
        return AttestationReceipt(
            mesh_id=response.mesh_id,
            anchor_hash=response.anchor_hash,
            dossier_tip=response.dossier_tip,
            chapter_hash=response.chapter_hash,
            verification_status=response.verification_status,
            polled_at=response.polled_at,
            witness_mesh=witness_mesh,
            receipt_hash=receipt_hash,
        )


@dataclass
class PollingAndAttestationLoop:
    witness_mesh: str
    _receipts: List[AttestationReceipt] = field(default_factory=list)
    _polled_meshes: Set[str] = field(default_factory=set)
    _tampered: bool = False

    def __post_init__(self):
        if not self.witness_mesh:
            raise PollingError("witness_mesh must be non-empty")

    def ingest(self, schedule: PollSchedule, response: PollResponse) -> AttestationReceipt:
        if response.mesh_id in self._polled_meshes:
            raise DuplicatePollError(
                f"mesh {response.mesh_id} already polled this cycle"
            )
        if response.anchor_hash != schedule.anchor_hash:
            raise PollingError("response anchor_hash does not match schedule")
        self._polled_meshes.add(response.mesh_id)
        receipt = AttestationReceipt.from_response(response, self.witness_mesh)
        self._receipts.append(receipt)
        return receipt

    def reading(self, anchor_hash: str) -> Dict:
        relevant = [r for r in self._receipts if r.anchor_hash == anchor_hash]
        invalid_count = sum(
            1 for r in relevant if r.verification_status == "invalid"
        )
        payload = {
            "anchor_hash": anchor_hash,
            "poll_count": len(relevant),
            "receipt_count": len(relevant),
            "invalid_count": invalid_count,
            "witness_mesh": self.witness_mesh,
            "mesh_ids": sorted(r.mesh_id for r in relevant),
        }
        reading_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()
        payload["reading_hash"] = reading_hash
        return payload

    def verify(self) -> bool:
        if self._tampered:
            return False
        for receipt in self._receipts:
            try:
                expected = hashlib.sha256(
                    json.dumps(
                        {
                            "mesh_id": receipt.mesh_id,
                            "anchor_hash": receipt.anchor_hash,
                            "dossier_tip": receipt.dossier_tip,
                            "chapter_hash": receipt.chapter_hash,
                            "verification_status": receipt.verification_status,
                            "polled_at": receipt.polled_at,
                            "witness_mesh": receipt.witness_mesh,
                        },
                        sort_keys=True,
                    ).encode()
                ).hexdigest()
                if receipt.receipt_hash != expected:
                    return False
            except Exception:
                return False
        return True

    def render_markdown(self, anchor_hash: str) -> str:
        relevant = [r for r in self._receipts if r.anchor_hash == anchor_hash]
        lines = [
            f"# Anchor Polling Attestation — {anchor_hash[:12]}...",
            "",
            f"Witness mesh: {self.witness_mesh}",
            f"Poll count: {len(relevant)}",
            "",
            "| Mesh | Status | Polled At | Receipt Hash |",
            "|---|---|---|---|",
        ]
        for r in relevant:
            lines.append(
                f"| {r.mesh_id} | {r.verification_status} | "
                f"{r.polled_at} | {r.receipt_hash[:12]}... |"
            )
        if not relevant:
            lines.append("| — | — | — | — |")
        return "\n".join(lines) + "\n"

    def _tamper_for_test(self) -> None:
        self._tampered = True
