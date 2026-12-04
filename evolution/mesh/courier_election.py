import time

class CourierElection:
    def __init__(self, trust_scores, rotation_hours=24):
        self.trust_scores = trust_scores
        self.rotation_hours = rotation_hours
        self.active_couriers = []
        self.last_rotation = time.time()

    def elect(self):
        ranked = sorted(self.trust_scores.items(), key=lambda x: x[1], reverse=True)
        self.active_couriers = [peer for peer, score in ranked[:3] if score >= 0.4]
        self.last_rotation = time.time()
        return self.active_couriers

    def strip(self, peer_id):
        if peer_id in self.active_couriers:
            self.active_couriers.remove(peer_id)
            return True
        return False

    def rotate_if_due(self):
        if (time.time() - self.last_rotation) / 3600 >= self.rotation_hours:
            return self.elect()
        return self.active_couriers

class CourierFailover:
    def __init__(self, election):
        self.election = election
        self.pending_seals = []

    def on_courier_failure(self, failed_courier, seal):
        self.election.strip(failed_courier)
        remaining = self.election.rotate_if_due()
        if remaining:
            next_courier = remaining[0]
            self.pending_seals.append({"seal": seal, "courier": next_courier, "reason": "courier-failed", "from": failed_courier})
            return next_courier
        return None
