"""WhyTraceCLI — command-line interface resolving clause identifiers through ClauseAncestryQuery."""
import hashlib
from dataclasses import dataclass, field
from typing import List, Dict, Optional


@dataclass
class WhyTraceResult:
    clause_id: str
    found: bool
    timeline: List[str] = field(default_factory=list)
    tree_rendered: str = ""
    result_seal: str = ""

    def compute_seal(self) -> str:
        payload = f"{self.clause_id}|{self.found}|{'|'.join(self.timeline)}"
        return hashlib.sha256(payload.encode()).hexdigest()

    def seal_result(self) -> None:
        self.result_seal = self.compute_seal()

    def verify(self) -> bool:
        return self.result_seal == self.compute_seal()


@dataclass
class WhyTraceCLI:
    ancestry_index: Dict[str, List[Dict]] = field(default_factory=dict)

    def why(self, clause_id: str) -> WhyTraceResult:
        entries = self.ancestry_index.get(clause_id)
        if entries is None:
            result = WhyTraceResult(clause_id, False)
        else:
            timeline = [f"{e['date']}: {e['event_type']} ({e['event_id']})" for e in entries]
            tree_lines = []
            for i, e in enumerate(entries):
                indent = "  " * i
                tree_lines.append(f"{indent}{e['event_id']} — {e['event_type']}")
            result = WhyTraceResult(clause_id, True, timeline, "\n".join(tree_lines))
        result.seal_result()
        return result

    def render(self, result: WhyTraceResult) -> str:
        if not result.found:
            return f"NOT FOUND: {result.clause_id}"
        header = f"WHY TRACE: {result.clause_id}"
        return f"{header}\n{result.tree_rendered}"
