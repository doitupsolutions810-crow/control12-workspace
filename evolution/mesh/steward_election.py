import time

class Steward:
    def __init__(self, peer_id, trust_score, mandate_hours=24):
        self.peer_id = peer_id
        self.trust_score = trust_score
        self.mandate_expires = time.time() + mandate_hours * 3600
        self.allowed_types = {"policy", "trust_floor"}
        self.active = True

    def can_ratify(self, amendment_type):
        if not self.active:
            return False, "steward inactive"
        if time.time() > self.mandate_expires:
            self.active = False
            return False, "mandate expired"
        if amendment_type not in self.allowed_types:
            return False, "out of scope for steward"
        return True, "authorized"

class Election:
    def __init__(self, peers, trust_scores, floor=0.40):
        self.peers = peers
        self.trust_scores = trust_scores
        self.floor = floor
        self.steward = None

    def elect(self, missed_heartbeats):
        if missed_heartbeats < 2:
            return None
        eligible = [(p, self.trust_scores.get(p, 0)) for p in self.peers if self.trust_scores.get(p, 0) >= self.floor]
        if not eligible:
            return None
        eligible.sort(key=lambda x: (-x[1], x[0]))
        winner = eligible[0][0]
        self.steward = Steward(winner, eligible[0][1])
        return self.steward

    def check_handback(self, heartbeat_returned):
        if heartbeat_returned and self.steward:
            self.steward.active = False
            self.steward = None
            return "handback complete"
        return "steward remains"
