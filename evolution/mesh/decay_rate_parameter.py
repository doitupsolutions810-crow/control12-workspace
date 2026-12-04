import hashlib, json

class DecayRateParameter:
    BOUNDS = (0.25, 2.0)
    def __init__(self, rate=1.0):
        lo, hi = self.BOUNDS
        if not lo <= rate <= hi:
            raise ValueError(f"rate {rate} outside bounds {self.BOUNDS}")
        self.rate = rate
    def seal(self):
        return hashlib.sha256(json.dumps({"rate": self.rate}, sort_keys=True).encode()).hexdigest()
    def read_from_envelope(self, envelope_config):
        return DecayRateParameter(envelope_config.get("decay_rate", 1.0))

class DecayRateParameterVerifier:
    def verify(self, param, sealed_hash):
        return param.seal() == sealed_hash
