import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional


class ReviewTrigger(Enum):
    SINGLE_CRISIS = "single_crisis"
    CRISIS_CLUSTER = "crisis_cluster"
    NONE = "none"


@dataclass
class CrisisMarker:
    session_id: str
    generation: int
    lockout_count: int
    timestamp: str
    sealed_hash: str


@dataclass
class ReviewSession:
    trigger: ReviewTrigger
    crisis_markers: List[CrisisMarker]
    preamble_section: str
    proposed_amendment: Optional[str]
    sealed_hash: str = ""

    def seal(self) -> str:
        payload = {
            "trigger": self.trigger.value,
            "markers": [m.sealed_hash for m in self.crisis_markers],
            "section": self.preamble_section,
            "amendment": self.proposed_amendment,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        self.sealed_hash = hashlib.sha256(canonical.encode()).hexdigest()
        return self.sealed_hash


class ReviewSessionTrigger:
    CLUSTER_THRESHOLD = 3
    PREAMBLE_SECTION = "emergency_thresholds"

    def __init__(self, markers: List[CrisisMarker]):
        self.markers = markers

    def evaluate(self) -> Optional[ReviewSession]:
        if not self.markers:
            return None
        if len(self.markers) >= self.CLUSTER_THRESHOLD:
            amendment = (
                f"Auto-proposed narrowing of {self.PREAMBLE_SECTION} "
                f"after {len(self.markers)} consecutive crisis lockouts"
            )
            session = ReviewSession(
                trigger=ReviewTrigger.CRISIS_CLUSTER,
                crisis_markers=self.markers,
                preamble_section=self.PREAMBLE_SECTION,
                proposed_amendment=amendment,
            )
        else:
            session = ReviewSession(
                trigger=ReviewTrigger.SINGLE_CRISIS,
                crisis_markers=self.markers,
                preamble_section=self.PREAMBLE_SECTION,
                proposed_amendment=None,
            )
        session.seal()
        return session


class ReviewSessionVerifier:
    @staticmethod
    def verify(session: ReviewSession) -> bool:
        recomputed = session.seal()
        return recomputed == session.sealed_hash
