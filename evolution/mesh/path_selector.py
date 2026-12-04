class PathSelector:
    def __init__(self, health_oracle, repair_history, route_memory, blend=0.5):
        self.oracle = health_oracle
        self.history = repair_history
        self.memory = route_memory
        self.blend = blend

    def score_route(self, path):
        trust_score = 1.0
        for peer in path:
            if self.history.is_suspicious(peer):
                return 0.0  # quarantined exclusion
            trust_score *= 0.9
        div = max(self.oracle.divergence(p) for p in path) if path else 0
        oracle_score = max(0.0, 1.0 - 0.3 * div)
        mem_score = self.memory.corridor_score(path) if self.memory.has_samples(path) else oracle_score
        if self.memory.is_stale(path):
            mem_score = oracle_score
        return self.blend * mem_score + (1 - self.blend) * oracle_score

    def select(self, candidates):
        scored = [(self.score_route(p), p) for p in candidates]
        scored.sort(reverse=True)
        # diversity cap: no single subgroup dominates
        top = []
        for s, p in scored:
            if s <= 0:
                continue
            subgroups = set(p)
            if top and subgroups & set(top[0][1]):
                if len([t for t in top if subgroups & set(t[1])]) >= len(top) // 2 + 1:
                    continue
            top.append((s, p))
            if len(top) >= 2:
                break
        return [p for _, p in top]

class FakeMemory:
    def __init__(self, scores, stale=False):
        self.scores = scores
        self.stale = stale
    def corridor_score(self, path):
        return self.scores.get(tuple(path), 0.5)
    def has_samples(self, path):
        return tuple(path) in self.scores
    def is_stale(self, path):
        return self.stale

class FakeOracle:
    def __init__(self, div):
        self.div = div
    def divergence(self, peer):
        return self.div.get(peer, 0)
