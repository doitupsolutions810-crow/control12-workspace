"""ScenarioPairGenerator — emits before/after synthetic scenarios from reclassified scars."""
import hashlib
from dataclasses import dataclass, field
from typing import List, Dict, Any


@dataclass
class ScenarioPair:
    scar_id: str
    root_cause_hash: str
    old_classification: str
    new_classification: str
    old_rule_scenario: str
    new_rule_scenario: str
    pair_seal: str = ""

    def compute_seal(self) -> str:
        payload = (f"{self.scar_id}|{self.root_cause_hash}|{self.old_classification}"
                   f"|{self.new_classification}|{self.old_rule_scenario}|{self.new_rule_scenario}")
        return hashlib.sha256(payload.encode()).hexdigest()

    def seal_pair(self) -> None:
        self.pair_seal = self.compute_seal()

    def verify(self) -> bool:
        return self.pair_seal == self.compute_seal()


@dataclass
class ScenarioPairGenerator:
    pairs: List[ScenarioPair] = field(default_factory=list)

    def generate_pair(self, scar_id: str, root_cause_hash: str,
                      old_classification: str, new_classification: str) -> ScenarioPair:
        old_scenario = f"assert_behavior_under_classification({old_classification!r}, root={root_cause_hash!r})"
        new_scenario = f"assert_behavior_under_classification({new_classification!r}, root={root_cause_hash!r})"
        pair = ScenarioPair(scar_id, root_cause_hash, old_classification,
                            new_classification, old_scenario, new_scenario)
        pair.seal_pair()
        self.pairs.append(pair)
        return pair

    def deduplicate_by_root_cause(self) -> List[ScenarioPair]:
        seen = set()
        unique = []
        for p in self.pairs:
            if p.root_cause_hash not in seen:
                seen.add(p.root_cause_hash)
                unique.append(p)
        return unique

    def verify_all(self) -> bool:
        return all(p.verify() for p in self.pairs)
