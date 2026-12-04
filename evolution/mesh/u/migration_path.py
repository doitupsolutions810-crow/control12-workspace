"""MigrationPath — staged bridge translating local-seal meshes into composite-receipt citizenship."""
import hashlib
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional


@dataclass
class MigrationRecord:
    node_id: str
    stage: str
    domestic_seal_intact: bool
    replay_passed: bool
    composite_citizenship: bool
    record_seal: str = ""

    def compute_seal(self) -> str:
        payload = (f"{self.node_id}|{self.stage}|{self.domestic_seal_intact}"
                   f"|{self.replay_passed}|{self.composite_citizenship}")
        return hashlib.sha256(payload.encode()).hexdigest()

    def seal_record(self) -> None:
        self.record_seal = self.compute_seal()

    def verify(self) -> bool:
        return self.record_seal == self.compute_seal()


@dataclass
class MigrationPath:
    records: List[MigrationRecord] = field(default_factory=list)
    rollback_tip: Optional[str] = None

    def migrate_node(self, node_id: str, replay_passed: bool) -> MigrationRecord:
        if replay_passed:
            rec = MigrationRecord(node_id, "full_migrant", True, True, True)
        else:
            rec = MigrationRecord(node_id, "gateway_translation", True, False, False)
        rec.seal_record()
        self.records.append(rec)
        return rec

    def partial_migration_keeps_domestic(self, node_id: str) -> MigrationRecord:
        rec = MigrationRecord(node_id, "partial", True, False, False)
        rec.seal_record()
        self.records.append(rec)
        return rec

    def rollback(self, prior_commons_tip: str) -> str:
        self.records = [r for r in self.records if r.stage == "domestic_only"]
        selfRollback_tip = prior_commons_tip
        return prior_commons_tip

    def verify_all(self) -> bool:
        return all(r.verify() for r in self.records)
