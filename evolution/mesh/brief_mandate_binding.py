from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Optional

from evolution.mesh.five_axis_brief import FiveAxisBrief
from evolution.mesh.latency_weighted_mandate import LatencyWeightedMandateReading


@dataclass(frozen=True)
class BriefMandateBinding:
    brief_hash: str
    mandate_hash: str
    election_id: str
    sealed_at: str

    @property
    def binding_hash(self) -> str:
        payload = {
            "brief_hash": self.brief_hash,
            "mandate_hash": self.mandate_hash,
            "election_id": self.election_id,
            "sealed_at": self.sealed_at,
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()


class BriefMandateBinder:
    @staticmethod
    def bind(
        brief: FiveAxisBrief,
        mandate: LatencyWeightedMandateReading,
        election_id: str,
        sealed_at: str,
    ) -> BriefMandateBinding:
        if not election_id:
            raise ValueError("election_id must be non-empty")
        if not sealed_at:
            raise ValueError("sealed_at must be non-empty")
        return BriefMandateBinding(
            brief_hash=brief.brief_hash,
            mandate_hash=mandate.mandate_hash,
            election_id=election_id,
            sealed_at=sealed_at,
        )

    @staticmethod
    def verify(binding: BriefMandateBinding, brief: FiveAxisBrief, mandate: LatencyWeightedMandateReading) -> bool:
        if binding.brief_hash != brief.brief_hash:
            return False
        if binding.mandate_hash != mandate.mandate_hash:
            return False
        recomputed = BriefMandateBinder.bind(
            brief, mandate, binding.election_id, binding.sealed_at
        )
        return recomputed.binding_hash == binding.binding_hash


class BindingRenderer:
    @staticmethod
    def render(binding: BriefMandateBinding) -> str:
        lines = [
            "# Brief-Mandate Binding",
            "",
            f"- election_id: {binding.election_id}",
            f"- brief_hash: {binding.brief_hash[:16]}...",
            f"- mandate_hash: {binding.mandate_hash[:16]}...",
            f"- sealed_at: {binding.sealed_at}",
            f"- binding_hash: {binding.binding_hash[:16]}...",
            "",
        ]
        return "\n".join(lines)
