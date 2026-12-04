import time

class RewireRule:
    def __init__(self, repair_history, pipe, interval_hours=6):
        self.history = repair_history
        self._pipe = pipe
        self.interval = interval_hours * 3600
        self.weights = {}  # peer -> weight
        self.last_run = 0

    def score_peer(self, peer):
        base = 1.0
        if self.history.is_suspicious(peer):
            base *= 0.25  # soft demotion
        repairs = sum(1 for e in self.history.events if e["subgroup"] == peer)
        base *= max(0.1, 1.0 - 0.15 * repairs)
        return base

    def run(self, peers):
        now = time.time()
        if now - self.last_run < self.interval:
            return None
        self.last_run = now
        new_weights = {p: self.score_peer(p) for p in peers}
        changes = {p: new_weights[p] - self.weights.get(p, 1.0) for p in peers}
        self.weights = new_weights
        self._pipe.seal("topology-rewire", {"weights": self.weights, "changes": changes})
        return changes

class PromotionRule:
    def __init__(self, clean_streaks, pipe, bonus_days=30, bonus=1.5):
        self.streaks = clean_streaks
        self._pipe = pipe
        self.bonus_days = bonus_days
        self.bonus = bonus

    def apply(self, peer, weight):
        if self.streaks.get(peer, 0) >= self.bonus_days:
            new_weight = weight * self.bonus
            self._pipe.seal("hub-promotion", {"peer": peer, "weight": new_weight, "streak": self.streaks[peer]})
            return new_weight
        return weight
