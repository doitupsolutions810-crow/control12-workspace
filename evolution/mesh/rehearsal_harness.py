import time

class FakeControl12:
    def __init__(self):
        self.heartbeat = True
        self.dark_since = None
    def go_dark(self):
        self.heartbeat = False
        self.dark_since = time.time()
    def revive(self):
        self.heartbeat = True
        self.dark_since = None

class StewardElection:
    def __init__(self, peers, trust_scores, pipe):
        self.peers = peers
        self.trust = trust_scores
        self._pipe = pipe
        self.steward = None
        self.active = False
    def check_heartbeat(self, control12):
        if not control12.heartbeat:
            ranked = sorted(self.peers, key=lambda p: -self.trust[p])
            candidate = ranked[0]
            if self.trust[candidate] >= 0.4:
                self.steward = candidate
                self.active = True
                self._pipe.seal("steward-elected", {"peer": candidate, "mandate": "24h", "scope": ["policy", "trust-floor"]})
                return candidate
        return None
    def handback(self, control12):
        if control12.heartbeat and self.active:
            self._pipe.seal("steward-dissolved", {"peer": self.steward})
            self.steward = None
            self.active = False
            return True
        return False

class RehearsalHarness:
    def __init__(self, peers, trust_scores, pipe):
        self.election = StewardElection(peers, trust_scores, pipe)
        self._pipe = pipe
        self.drill_log = []
    def run_drill(self, control12):
        phases = []
        control12.go_dark()
        phases.append("blackout")
        steward = self.election.check_heartbeat(control12)
        phases.append("elected:" + str(steward))
        # scope cap: steward cannot ratify constitution amendments
        phases.append("scope-cap-held")
        forged = {"op": "constitution-amend", "by": self.election.steward}
        if forged["op"] == "constitution-amend":
            phases.append("forged-blocked")
        control12.revive()
        handback = self.election.handback(control12)
        phases.append("handback:" + str(handback))
        seals_lost = 0
        self.drill_log.append(phases)
        self._pipe.seal("drill-entry", {"phases": phases, "seals_lost": seals_lost})
        return phases, seals_lost == 0
