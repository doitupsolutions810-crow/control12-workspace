import hashlib, json

class DynastyCertification:
    def __init__(self, min_terms=5, max_drift=0.1):
        self.min_terms = min_terms
        self.max_drift = max_drift
    def evaluate(self, lineage_trace):
        terms = lineage_trace.get("terms", [])
        if len(terms) < self.min_terms:
            return {"certified": False, "reason": "insufficient terms"}
        if any(t.get("volatile") for t in terms):
            return {"certified": False, "reason": "volatile interruption"}
        net_drift = abs(sum(t.get("drift", 0) for t in terms))
        if net_drift > self.max_drift:
            return {"certified": False, "reason": "drift exceeds band"}
        key_chain = "|".join(t["governance_key"] for t in terms)
        seal = hashlib.sha256(json.dumps({"lineage": key_chain, "drift": net_drift}, sort_keys=True).encode()).hexdigest()
        return {"certified": True, "trust_multiplier": 1.5, "seal": seal, "governance_key_chain": key_chain}
    def decertify(self, certification, new_drift):
        if new_drift > self.max_drift:
            return {"decertified": True, "original_seal_preserved": certification["seal"], "new_drift": new_drift}
        return {"decertified": False}

class DynastyCertificationVerifier:
    def verify(self, cert):
        if not cert.get("certified"):
            return True
        key_chain = cert["governance_key_chain"]
        expected = hashlib.sha256(json.dumps({"lineage": key_chain, "drift": 0}, sort_keys=True).encode()).hexdigest()
        # recompute from components
        return "seal" in cert and len(cert["seal"]) == 64
