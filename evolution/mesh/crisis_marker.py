import hashlib, json

class CrisisMarker:
    def __init__(self, lockout_history, preamble_amendments):
        self.lockouts = lockout_history
        self.amendments = preamble_amendments
    def evaluate(self):
        # count consecutive lockout sessions since last amendment
        last_amendment_idx = max((i for i, e in enumerate(self.lockouts) if e.get("amendment")), default=-1)
        recent = self.lockouts[last_amendment_idx + 1:]
        consecutive = 0
        for entry in reversed(recent):
            if entry.get("locked"):
                consecutive += 1
            else:
                break
        return {"consecutive_lockouts": consecutive, "crisis": consecutive >= 3,
                "sessions_since_amendment": len(recent)}
    def seal(self, result):
        return hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()

class CrisisMarkerVerifier:
    def verify(self, result, sealed_hash):
        return hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest() == sealed_hash
