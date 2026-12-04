"""ClauseAncestryQuery — walks the unified chapter's citation graph backward from any clause to its source event."""
import hashlib
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any


@dataclass
class ProvenanceLink:
    clause_id: str
    source_event_id: str
    source_event_type: str
    seal_hash: str
    parent_clause: Optional[str] = None

    def compute_seal(self) -> str:
        payload = (f"{self.clause_id}|{self.source_event_id}|{self.source_event_type}"
                   f"|{self.seal_hash}|{self.parent_clause or ''}")
        return hashlib.sha256(payload.encode()).hexdigest()


@dataclass
class ClauseAncestryQuery:
    citation_graph: Dict[str, List[ProvenanceLink]] = field(default_factory=dict)

    def add_link(self, link: ProvenanceLink) -> None:
        self.citation_graph.setdefault(link.clause_id, []).append(link)

    def trace(self, clause_id: str) -> List[ProvenanceLink]:
        return list(self.citation_graph.get(clause_id, []))

    def trace_tree(self, clause_id: str) -> Dict[str, Any]:
        links = self.citation_graph.get(clause_id, [])
        if not links:
            return {"clause_id": clause_id, "provenance": [], "children": []}
        return {
            "clause_id": clause_id,
            "provenance": [l.source_event_id for l in links],
            "children": [self.trace_tree(l.clause_id) for l in links if l.parent_clause == clause_id],
        }

    def query_seal(self, clause_id: str) -> Optional[str]:
        links = self.citation_graph.get(clause_id, [])
        if links:
            chain = "|".join(l.compute_seal() for l in links)
            return hashlib.sha256(chain.encode()).hexdigest()
        return None
