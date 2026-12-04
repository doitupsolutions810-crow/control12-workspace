import hashlib
import json
from dataclasses import dataclass, asdict
from typing import Optional


GENERATION_LENGTH = 1  # one full generation of seal-chain entries
PROBATION_TRUST_WEIGHT = 0.5  # half weight during probation
FULL_STANDING_WEIGHT = 1.0


class ProbationConstructionError(ValueError):
    pass


class ProbationVerificationError(ValueError):
    pass


@dataclass(frozen=True)
class ReinstatementInput:
    mesh_id: str
    reinstatement_receipt_hash: str
    four_axis_composite: float
    generation_start_seal: str

    def __post_init__(self):
        if not self.mesh_id:
            raise ProbationConstructionError("mesh_id must be non-empty")
        if not self.reinstatement_receipt_hash:
            raise ProbationConstructionError("reinstatement_receipt_hash must be non-empty")
        if not (0.0 <= self.four_axis_composite <= 1.0):
            raise ProbationConstructionError("four_axis_composite out of bounds")
        if not self.generation_start_seal:
            raise ProbationConstructionError("generation_start_seal must be non-empty")


@dataclass(frozen=True)
class ProbationStatusReading:
    mesh_id: str
    reinstatement_receipt_hash: str
    probation_active: bool
    trust_weight: float
    four_axis_composite: float
    weighted_composite: float
    generations_elapsed: int
    generation_start_seal: str
    current_seal: str
    probation_hash: str

    def to_dict(self):
        return asdict(self)


class ProbationaryBorderStatus:
    """Tracks a reinstated mesh's reduced trust weight for one generation."""

    def __init__(self, reinstatement: ReinstatementInput):
        self.reinstatement = reinstatement

    def evaluate(self, current_seal: str, seals_since_reinstatement: int) -> ProbationStatusReading:
        if not current_seal:
            raise ProbationConstructionError("current_seal must be non-empty")
        if seals_since_reinstatement < 0:
            raise ProbationConstructionError("seals_since_reinstatement cannot be negative")

        generations_elapsed = seals_since_reinstatement // GENERATION_LENGTH
        probation_active = generations_elapsed < GENERATION_LENGTH
        trust_weight = PROBATION_TRUST_WEIGHT if probation_active else FULL_STANDING_WEIGHT
        weighted_composite = self.reinstatement.four_axis_composite * trust_weight

        payload = {
            "mesh_id": self.reinstatement.mesh_id,
            "reinstatement_receipt_hash": self.reinstatement.reinstatement_receipt_hash,
            "probation_active": probation_active,
            "trust_weight": trust_weight,
            "four_axis_composite": self.reinstatement.four_axis_composite,
            "weighted_composite": weighted_composite,
            "generations_elapsed": generations_elapsed,
            "generation_start_seal": self.reinstatement.generation_start_seal,
            "current_seal": current_seal,
        }
        probation_hash = hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()

        return ProbationStatusReading(
            mesh_id=self.reinstatement.mesh_id,
            reinstatement_receipt_hash=self.reinstatement.reinstatement_receipt_hash,
            probation_active=probation_active,
            trust_weight=trust_weight,
            four_axis_composite=self.reinstatement.four_axis_composite,
            weighted_composite=weighted_composite,
            generations_elapsed=generations_elapsed,
            generation_start_seal=self.reinstatement.generation_start_seal,
            current_seal=current_seal,
            probation_hash=probation_hash,
        )


class ProbationaryBorderStatusVerifier:
    """Recomputes a probation reading independently."""

    @staticmethod
    def verify(reading: ProbationStatusReading) -> bool:
        payload = {
            "mesh_id": reading.mesh_id,
            "reinstatement_receipt_hash": reading.reinstatement_receipt_hash,
            "probation_active": reading.probation_active,
            "trust_weight": reading.trust_weight,
            "four_axis_composite": reading.four_axis_composite,
            "weighted_composite": reading.weighted_composite,
            "generations_elapsed": reading.generations_elapsed,
            "generation_start_seal": reading.generation_start_seal,
            "current_seal": reading.current_seal,
        }
        expected = hashlib.sha256(
            json.dumps(payload, sort_keys=True).encode()
        ).hexdigest()
        return expected == reading.probation_hash


class ProbationMarkdownRenderer:
    """Zero-JavaScript markdown for the audit page."""

    @staticmethod
    def render(reading: ProbationStatusReading) -> str:
        status = "PROBATION ACTIVE" if reading.probation_active else "FULL STANDING RESTORED"
        lines = [
            f"# Probationary Border Status — {reading.mesh_id}",
            "",
            f"**Status:** {status}",
            f"**Trust weight:** {reading.trust_weight}",
            f"**Four-axis composite:** {reading.four_axis_composite}",
            f"**Weighted composite:** {reading.weighted_composite}",
            f"**Generations elapsed:** {reading.generations_elapsed}",
            f"**Generation start seal:** {reading.generation_start_seal[:12]}...",
            f"**Current seal:** {reading.current_seal[:12]}...",
            f"**Probation hash:** {reading.probation_hash[:16]}...",
        ]
        return "\n".join(lines)
