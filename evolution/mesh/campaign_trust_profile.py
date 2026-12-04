import hashlib, json

class CampaignTrustProfile:
    def __init__(self, decay_rate=1.0):
        self.decay_rate = max(0.25, min(2.0, decay_rate))
    def opening_offset(self, dynasty_rank):
        if dynasty_rank is None:
            return 0
        if dynasty_rank <= 10:
            return 15
        return -10
    def current_offset(self, dynasty_rank, cycles_elapsed):
        base = self.opening_offset(dynasty_rank)
        return base - self.decay_rate * cycles_elapsed
    def seal(self, profile):
        return hashlib.sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest()

class CampaignTrustProfileVerifier:
    def verify(self, profile, sealed_hash):
        return hashlib.sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest() == sealed_hash
