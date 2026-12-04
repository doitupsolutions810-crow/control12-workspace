import hashlib
import json
from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class ProbationRecord:
    node_id: str
    fitness_contribution: float
    witness_compliance: float
    climate_alignment: float
    days_served: int
    sealed_at: str

    def to_dict(self):
        return asdict(self)


@dataclass
class PromotionSeal:
    node_id: str
    probation_hash: str
    chamber_verdict: str
    ratification_quorum: int
    probation_appendix: dict
    sealed_at: str
    seal_hash: str = ""

    def compute_hash(self) -> str:
        payload = {
            "node_id": self.node_id,
            "probation_hash": self.probation_hash,
            "chamber_verdict": self.chamber_verdict,
            "ratification_quorum": self.ratification_quorum,
            "probation_appendix": self.probation_appendix,
            "sealed_at": self.sealed_at,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()

    def seal(self) -> "PromotionSeal":
        self.seal_hash = self.compute_hash()
        return self

    def to_dict(self):
        return asdict(self)


class PromotionSealBinder:
    def __init__(self, quorum_threshold: int = 3):
        self.quorum_threshold = quorum_threshold
        self._seals: dict[str, PromotionSeal] = []

    def bind(self, probation: ProbationRecord, chamber_verdict: str,
             ratification_quorum: int, sealed_at: str) -> Optional[PromotionSeal]:
        if ratification_quorum < self.quorum_threshold:
            return None
        if chamber_verdict not in ("promote", "reject"):
            return None
        appendix = probation.to_dict()
        probation_hash = hashlib.sha256(
            json.dumps(appendix, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        seal = PromotionSeal(
            node_id=probation.node_id,
            probation_hash=probation_hash,
            chamber_verdict=chamber_verdict,
            ratification_quorum=ratification_quorum,
            probation_appendix=appendix,
            sealed_at=sealed_at,
        )
        seal.seal()
        self._seals.append(seal)
        return seal

    def latest_for(self, node_id: str) -> Optional[PromotionSeal]:
        matches = [s for s in self._seals if s.node_id == node_id]
        return matches[-1] if matches else None

    def verify(self, seal: PromotionSeal) -> bool:
        return seal.seal_hash == seal.compute_hash()


class PromotionSealVerifier:
    @staticmethod
    def verify(seal: PromotionSeal) -> bool:
        return seal.seal_hash == seal.compute_hash()

    @staticmethod
    def appendix_matches(seal: PromotionSeal, probation: ProbationRecord) -> bool:
        appendix_hash = hashlib.sha256(
            json.dumps(probation.to_dict(), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        return appendix_hash == seal.probation_hash
