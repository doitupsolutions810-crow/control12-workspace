import hashlib, json

class ReplayExamResult:
    def __init__(self, node_id):
        self.node_id = node_id
    def evaluate(self, reconstructed_events, total_events):
        completeness = len(reconstructed_events) / total_events if total_events else 0
        missed = [e for e in total_events if e not in reconstructed_events] if isinstance(total_events, list) else []
        if isinstance(total_events, int):
            missed = list(range(total_events))[len(reconstructed_events):]
        bonus = 0.1 if completeness == 1.0 else 0.0
        return {"node_id": self.node_id, "completeness": completeness, "missed_events": missed,
                "fidelity_bonus": bonus, "hashes": [hashlib.sha256(str(e).encode()).hexdigest() for e in (reconstructed_events if isinstance(reconstructed_events, list) else [])]}
    def seal(self, result):
        return hashlib.sha256(json.dumps({k: v for k, v in result.items() if k != "hashes"}, sort_keys=True).encode()).hexdigest()

class ReplayExamResultVerifier:
    def verify(self, result, sealed_hash):
        core = {k: v for k, v in result.items() if k != "hashes"}
        return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest() == sealed_hash
