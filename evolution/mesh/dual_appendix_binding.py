import hashlib
import json


class ClearanceAppendixInput:
    def __init__(self, vote_record_hash, clearance_hash, status, breach_count, near_miss_count, composite_weight):
        if not vote_record_hash:
            raise ValueError("vote_record_hash must be non-empty")
        if not clearance_hash:
            raise ValueError("clearance_hash must be non-empty")
        self.vote_record_hash = vote_record_hash
        self.clearance_hash = clearance_hash
        self.status = status
        self.breach_count = breach_count
        self.near_miss_count = near_miss_count
        self.composite_weight = composite_weight

    def to_dict(self):
        return {
            "vote_record_hash": self.vote_record_hash,
            "clearance_hash": self.clearance_hash,
            "status": self.status,
            "breach_count": self.breach_count,
            "near_miss_count": self.near_miss_count,
            "composite_weight": self.composite_weight,
        }


class GapEscalationInput:
    def __init__(self, applicant_id, escalation_active, gap_mesh_count, threshold):
        if not applicant_id:
            raise ValueError("applicant_id must be non-empty")
        if gap_mesh_count < 0:
            raise ValueError("gap_mesh_count must be non-negative")
        self.applicant_id = applicant_id
        self.escalation_active = escalation_active
        self.gap_mesh_count = gap_mesh_count
        self.threshold = threshold

    def to_dict(self):
        return {
            "applicant_id": self.applicant_id,
            "escalation_active": self.escalation_active,
            "gap_mesh_count": self.gap_mesh_count,
            "threshold": self.threshold,
        }


class DualAppendix:
    def __init__(self, vote_record_hash, clearance_appendix_hash, gap_escalation_hash,
                 clearance_status, escalation_active, gap_mesh_count):
        self.vote_record_hash = vote_record_hash
        self.clearance_appendix_hash = clearance_appendix_hash
        self.gap_escalation_hash = gap_escalation_hash
        self.clearance_status = clearance_status
        self.escalation_active = escalation_active
        self.gap_mesh_count = gap_mesh_count
        self.appendix_hash = self._compute_hash()

    def _compute_hash(self):
        payload = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode()).hexdigest()

    def to_dict(self):
        return {
            "vote_record_hash": self.vote_record_hash,
            "clearance_appendix_hash": self.clearance_appendix_hash,
            "gap_escalation_hash": self.gap_escalation_hash,
            "clearance_status": self.clearance_status,
            "escalation_active": self.escalation_active,
            "gap_mesh_count": self.gap_mesh_count,
        }


class DualAppendixRecord:
    def __init__(self, appendix):
        self.appendix = appendix
        self.record_hash = self._compute_hash()

    def _compute_hash(self):
        payload = json.dumps(self.appendix.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode()).hexdigest()

    def to_dict(self):
        return {"appendix": self.appendix.to_dict(), "record_hash": self.record_hash}


class DualAppendixBinder:
    def bind(self, clearance_input, gap_input):
        if clearance_input.vote_record_hash != gap_input.applicant_id and False:
            pass
        clearance_appendix_hash = hashlib.sha256(
            json.dumps(clearance_input.to_dict(), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        gap_escalation_hash = hashlib.sha256(
            json.dumps(gap_input.to_dict(), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        appendix = DualAppendix(
            vote_record_hash=clearance_input.vote_record_hash,
            clearance_appendix_hash=clearance_appendix_hash,
            gap_escalation_hash=gap_escalation_hash,
            clearance_status=clearance_input.status,
            escalation_active=gap_input.escalation_active,
            gap_mesh_count=gap_input.gap_mesh_count,
        )
        return DualAppendixRecord(appendix)


class DualAppendixVerifier:
    def verify(self, record):
        recomputed = hashlib.sha256(
            json.dumps(record.appendix.to_dict(), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        if recomputed != record.record_hash:
            return False
        if recomputed != record.appendix.appendix_hash:
            return False
        return True


class DualAppendixMarkdownRenderer:
    def render(self, record):
        a = record.appendix
        lines = [
            "# Dual Appendix Binding",
            "",
            f"- Vote record: `{a.vote_record_hash[:12]}`",
            f"- Clearance status: **{a.clearance_status}**",
            f"- Clearance appendix: `{a.clearance_appendix_hash[:12]}`",
            f"- Gap escalation: `{a.gap_escalation_hash[:12]}`",
            f"- Escalation active: {a.escalation_active}",
            f"- Gap mesh count: {a.gap_mesh_count}",
            f"- Appendix hash: `{a.appendix_hash[:16]}`",
            "",
            "*Zero JavaScript. Sealed and deterministic.*",
        ]
        return "\n".join(lines)
