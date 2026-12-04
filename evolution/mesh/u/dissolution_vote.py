"""DissolutionVote — triggers when migrant share crosses seventy percent, auto-drafting retirement of the domestic seal layer."""
import hashlib
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class DissolutionProposal:
    local_seal_federation: str
    migrant_share: float
    migration_census_hash: str
    proposal_seal: str = ""
    ratified: bool = False
    rejected: bool = False
    generations_since_rejection: int = 0

    def compute_seal(self) -> str:
        payload = f"{self.local_seal_federation}|{self.migrant_share}|{self.migration_census_hash}"
        return hashlib.sha256(payload.encode()).hexdigest()

    def seal_proposal(self) -> None:
        self.proposal_seal = self.compute_seal()

    def verify(self) -> bool:
        return self.proposal_seal == self.compute_seal()


@dataclass
class DissolutionVote:
    threshold: float = 0.70
    proposals: List[DissolutionProposal] = field(default_factory=list)
    active_counter: Optional[int] = None

    def check_trigger(self, federation_id: str, migrant_share: float,
                      census_hash: str) -> Optional[DissolutionProposal]:
        if self.active_counter is not None:
            self.active_counter += 1
            if self.active_counter >= 1:
                self.active_counter = None
            return None
        if migrant_share >= self.threshold:
            prop = DissolutionProposal(federation_id, migrant_share, census_hash)
            prop.seal_proposal()
            self.proposals.append(prop)
            return prop
        return None

    def ratify(self, proposal: DissolutionProposal) -> bool:
        if proposal in self.proposals and proposal.verify():
            proposal.ratified = True
            return True
        return False

    def reject(self, proposal: DissolutionProposal) -> None:
        proposal.rejected = True
        self.active_counter = 0

    def verify_all(self) -> bool:
        return all(p.verify() for p in self.proposals)
