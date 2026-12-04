import time
import math


class CorridorStats:
    def __init__(self, half_life_days=7):
        if half_life_days <= 0:
            raise ValueError("half_life_days must be positive")
        self.samples = []
        self.half_life = half_life_days * 86400

    def record(self, corridor, latency_ms, outcome):
        if latency_ms < 0:
            raise ValueError("latency_ms must be non-negative")
        if outcome not in ("delivered", "dropped"):
            raise ValueError("outcome must be 'delivered' or 'dropped'")
        self.samples.append({
            "corridor": corridor,
            "latency": latency_ms,
            "outcome": outcome,
            "ts": time.time(),
        })

    def _weight(self, sample):
        age = max(0.0, time.time() - sample["ts"])
        return math.pow(0.5, age / self.half_life)

    def success_rate(self, corridor):
        relevant = [sample for sample in self.samples if sample["corridor"] == corridor]
        if not relevant:
            return None
        total_weight = sum(self._weight(sample) for sample in relevant)
        good_weight = sum(
            self._weight(sample)
            for sample in relevant
            if sample["outcome"] == "delivered"
        )
        return good_weight / total_weight if total_weight else 0.0

    def median_latency(self, corridor):
        latencies = sorted(
            sample["latency"]
            for sample in self.samples
            if sample["corridor"] == corridor
        )
        if not latencies:
            return None
        middle = len(latencies) // 2
        if len(latencies) % 2:
            return latencies[middle]
        return (latencies[middle - 1] + latencies[middle]) / 2

    def sample_count(self, corridor):
        return sum(1 for sample in self.samples if sample["corridor"] == corridor)


class PathSelector:
    def __init__(self, corridor_stats, health_oracle, blend=0.5):
        if not 0.0 <= blend <= 1.0:
            raise ValueError("blend must be between 0 and 1")
        self.stats = corridor_stats
        self.oracle = health_oracle
        self.blend = blend

    def _oracle_score(self, peers):
        divergence = self.oracle.get_divergence(peers)
        return max(0.0, min(1.0, 1.0 - (divergence / 10.0)))

    def score_route(self, corridor, peers):
        oracle_score = self._oracle_score(peers)
        if self.stats.sample_count(corridor) < 3:
            # No reliable route history: missing memory contributes zero confidence.
            return (1.0 - self.blend) * oracle_score

        success_rate = self.stats.success_rate(corridor)
        latency = self.stats.median_latency(corridor)
        memory_score = (success_rate or 0.0) * (1.0 / (1.0 + (latency or 1000.0) / 100.0))
        return (
            self.blend * memory_score
            + (1.0 - self.blend) * oracle_score
        )

    def select(self, corridors):
        scored = []
        for corridor, peers in corridors:
            scored.append((self.score_route(corridor, peers), corridor))
        scored.sort(reverse=True)
        return [corridor for _, corridor in scored[:2]]
