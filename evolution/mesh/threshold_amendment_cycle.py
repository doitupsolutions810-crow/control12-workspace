import hashlib, json

class ThresholdAmendmentCycle:
    def __init__(self, verdict, lockout_history, current_thresholds):
        self.verdict = verdict
        self.lockouts = lockout_history
        self.thresholds = current_thresholds
    def draft(self):
        if self.verdict == "too_tight":
            direction = "loosen"
            new_val = self.thresholds.get("sensitivity", 0.5) - 0.1
        elif self.verdict == "too_loose":
            direction = "tighten"
            new_val = self.thresholds.get("sensitivity", 0.5) + 0.1
        else:
            return None
        proposal = {"direction": direction, "old_value": self.thresholds.get("sensitivity"), "new_value": new_val,
                    "lockout_count": len(self.lockouts), "witness_appendix": self.verdict != "missing_witness"}
        if not proposal["witness_appendix"]:
            return None
        return proposal
    def seal(self, proposal):
        if proposal is None:
            return None
        return hashlib.sha256(json.dumps(proposal, sort_keys=True).encode()).hexdigest()

class ThresholdAmendmentCycleVerifier:
    def verify(self, proposal, sealed_hash):
        if proposal is None:
            return sealed_hash is None
        return hashlib.sha256(json.dumps(proposal, sort_keys=True).encode()).hexdigest() == sealed_hash
