import time
import math

class CorridorStats:
    def __init__(self, half_life_days=7):
        self.samples = []
        self.half_life = half_life_days * 86400

    def record(self, corridor, latency_ms, outcome):
        self.samples.append({"corridor": corridor, "latency": latency_ms, "outcome": outcome, "ts": time.time()})

    def _weight(self, sample):
        age = time.time() - sample["ts"]
        return math.pow(0.5, age / self.half_life)

    def success_rate(self, corridor):
        relevant = [s for s in self.samples if s["corridor"] == corridor]
        if not relevant:
            return None
        total_w = sum(self._weight(s) for s in relevant)
        good_w = sum(self._weight(s) for s in relevant if s["outcome"] == "delivered")
        return good_w / total_w

    def median_latency(self, corridor):
        relevant = sorted([s["latency"] for s in self.samples if s["corridor"] == corridor])
        if not relevant:
            return None
        n = len(relevant)
        return relevant[n // 2]

    def sample_count(self, corridor):
        return sum(1 for s in self.samples if s["corridor"] == corridor)

class PathSelector:
    def __init__(self, corridor_stats, health_oracle, blend=0.5):
        self.stats = corridor_stats
        self.oracle = health_oracle
        self.blend = blend

    def score_route(self, corridor, peers):
        mem_samples = self.stats.sample_count(corridor)
        if mem_samples < 3:
            oracle_score = self.oracle.get_divergence(peers)
            return 1.0 - (oracle_score / 10.0)
        sr = self.stats.success_rate(corridor) or 0.0
        lat = self.stats.median_latency(corridor) or 1000.0
        mem_score = sr * (1.0 / (1.0 + lat / 100.0))
        oracle_score = 1.0 - (self.oracle.get_divergence(peers) / 10.0)
        return self.blend * mem_score + self.blend * oracle_score

    def select(self, corridors):
        scored = []
        for corridor, peers in corridors:
            scored.append((self.score_route(corridor, peers), corridor))
        scored.sort(reverse=True)
        return [c for _, c in scored[:2]]
