import hashlib, json

class ProbationLedger:
    def __init__(self, attest_pipe):
        self.attest = attest_pipe
        self.windows = {}  # peer -> clean count

    def record_clean(self, peer_id, required):
        self.windows[peer_id] = self.windows.get(peer_id, 0) + 1
        if self.windows[peer_id] >= required:
            return True
        return False

    def reset(self, peer_id):
        self.windows[peer_id] = 0

class ReinstatementSealer:
    def __init__(self, attest_pipe, trust_store):
        self.attest = attest_pipe
        self.trust = trust_store

    def reinstate(self, peer_id, old_score, new_score, duration_hours):
        entry = {'op': 'recovery', 'peer': peer_id, 'old_score': old_score,
                 'new_score': new_score, 'probation_duration_h': duration_hours}
        self.attest.seal('reinstatement', entry)
        self.trust[peer_id] = new_score
        return entry
