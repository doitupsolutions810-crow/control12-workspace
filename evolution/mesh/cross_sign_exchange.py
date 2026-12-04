import hashlib, json

class CrossSignExchange:
    def __init__(self, bridge_attestations):
        self.attestations = bridge_attestations
    def collect(self, replay_hash_log):
        return {"log_hash": hashlib.sha256(json.dumps(replay_hash_log, sort_keys=True).encode()).hexdigest(), "attestations": self.attestations}
    def seal(self, collected):
        payload = json.dumps(collected, sort_keys=True).encode()
        return hashlib.sha256(payload).hexdigest()
    def verify(self, receipt, collected):
        return receipt == self.seal(collected) and len(collected["attestations"]) > len(self.attestations) // 2

class CrossSignVerifier:
    def __init__(self, exchange):
        self.exchange = exchange
    def verify(self, receipt, collected):
        return self.exchange.verify(receipt, collected)
