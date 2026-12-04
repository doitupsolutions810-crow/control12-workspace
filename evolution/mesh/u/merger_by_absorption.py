"""MergerByAbsorption — one federation absorbs another, chaining both genesis chapters under a single composite root."""
import hashlib
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class AbsorbedAppendix:
    source_federation: str
    crisis_markers: List[str] = field(default_factory=list)
    threshold_amendments: List[str] = field(default_factory=list)
    steward_lineages: List[str] = field(default_factory=list)
    advisory_local_seals: List[str] = field(default_factory=list)


@dataclass
class MergedChapter:
    absorbing_federation: str
    absorbed_federation: str
    absorbing_chain_hash: str
    absorbed_chain_hash: str
    unified_tip: str = ""
    appendix: Optional[AbsorbedAppendix] = None
    merge_seal: str = ""

    def compute_seal(self) -> str:
        payload = (f"{self.absorbing_federation}|{self.absorbed_federation}"
                   f"|{self.absorbing_chain_hash}|{self.absorbed_chain_hash}")
        return hashlib.sha256(payload.encode()).hexdigest()

    def seal_merge(self) -> None:
        self.unified_tip = hashlib.sha256(
            f"{self.absorbing_chain_hash}+{self.absorbed_chain_hash}".encode()
        ).hexdigest()
        self.merge_seal = self.compute_seal()

    def verify(self) -> bool:
        return self.merge_seal == self.compute_seal()


@dataclass
class MergerByAbsorption:
    merges: List[MergedChapter] = field(default_factory=list)

    def absorb(self, absorbing_id: str, absorbed_id: str,
               absorbing_chain_hash: str, absorbed_chain_hash: str,
               replay_match: bool,
               unratified_local_seals: List[str] = None) -> Optional[MergedChapter]:
        if not replay_match:
            return None
        chapter = MergedChapter(absorbing_id, absorbed_id,
                                absorbing_chain_hash, absorbed_chain_hash)
        appendix = AbsorbedAppendix(absorbed_id)
        if unratified_local_seals:
            appendix.advisory_local_seals = list(unratified_local_seals)
        chapter.appendix = appendix
        chapter.seal_merge()
        self.merges.append(chapter)
        return chapter

    def verify_all(self) -> bool:
        return all(m.verify() for m in self.merges)
