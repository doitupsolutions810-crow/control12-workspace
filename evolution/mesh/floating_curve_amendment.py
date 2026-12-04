import hashlib, json

class FloatingCurveAmendment:
    def __init__(self, ratification_history, election_volatility):
        self.history = ratification_history
        self.volatility = election_volatility
    def propose(self):
        if len(self.history) < 3:
            return None
        if self.volatility < 0.3:
            return {"type": "lock", "rate": self.history[-1]["rate"], "rationale": "stable elections"}
        if self.volatility > 0.7:
            return {"type": "float", "bounds": (0.25, 2.0), "rationale": "volatile elections"}
        return None
    def seal(self, proposal):
        if proposal is None:
            return None
        return hashlib.sha256(json.dumps(proposal, sort_keys=True).encode()).hexdigest()
    def validate_bounds(self, proposal):
        if proposal is None:
            return True
        if proposal["type"] == "float":
            lo, hi = proposal["bounds"]
            return lo >= 0.25 and hi <= 2.0
        return True

class FloatingCurveAmendmentVerifier:
    def verify(self, proposal, sealed_hash):
        if proposal is None:
            return sealed_hash is None
        return hashlib.sha256(json.dumps(proposal, sort_keys=True).encode()).hexdigest() == sealed_hash
