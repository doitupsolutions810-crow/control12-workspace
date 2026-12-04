import hashlib
import json
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass(frozen=True)
class ClearanceAppendix:
    vote_id: str
    crisis_class: str
    clearance_status: str
    clearance_hash: str
    breach_count: int
    near_miss_count: int
    composite_weight: float
    sealed_at: str

    def payload_hash(self) -> str:
        canonical = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class ClearanceAppendixRecord:
    appendix: ClearanceAppendix
    appendix_hash: str
    vote_record_hash: str

    def seal_hash(self) -> str:
        canonical = json.dumps(
            {"appendix_hash": self.appendix_hash, "vote_record_hash": self.vote_record_hash},
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode()).hexdigest()


class ClearanceAppendixBinder:
    def __init__(self, vote_id: str, crisis_class: str, clearance_reading: dict, vote_record_hash: str):
        if not vote_id:
            raise ValueError("vote_id must be non-empty")
        if not crisis_class:
            raise ValueError("crisis_class must be non-empty")
        if not isinstance(clearance_reading, dict):
            raise ValueError("clearance_reading must be a dict")
        required = {"status", "breach_count", "near_miss_count", "composite_weight", "sealed_at", "reading_hash"}
        missing = required - set(clearance_reading.keys())
        if missing:
            raise ValueError(f"clearance_reading missing keys: {sorted(missing)}")
        if not vote_record_hash:
            raise ValueError("vote_record_hash must be non-empty")
        self.vote_id = vote_id
        self.crisis_class = crisis_class
        self.clearance_reading = clearance_reading
        self.vote_record_hash = vote_record_hash

    def bind(self) -> ClearanceAppendixRecord:
        appendix = ClearanceAppendix(
            vote_id=self.vote_id,
            crisis_class=self.crisis_class,
            clearance_status=self.clearance_reading["status"],
            clearance_hash=self.clearance_reading["reading_hash"],
            breach_count=int(self.clearance_reading["breach_count"]),
            near_miss_count=int(self.clearance_reading["near_miss_count"]),
            composite_weight=float(self.clearance_reading["composite_weight"]),
            sealed_at=str(self.clearance_reading["sealed_at"]),
        )
        appendix_hash = appendix.payload_hash()
        return ClearanceAppendixRecord(
            appendix=appendix,
            appendix_hash=appendix_hash,
            vote_record_hash=self.vote_record_hash,
        )


class ClearanceAppendixVerifier:
    @staticmethod
    def verify(record: ClearanceAppendixRecord) -> bool:
        if record.appendix.payload_hash() != record.appendix_hash:
            return False
        return True

    @staticmethod
    def verify_against_vote(record: ClearanceAppendixRecord, vote_record_hash: str) -> bool:
        if record.vote_record_hash != vote_record_hash:
            return False
        return ClearanceAppendixVerifier.verify(record)
