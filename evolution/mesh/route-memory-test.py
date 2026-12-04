import route_memory as rm
import time

class FakeOracle:
    def __init__(self, div):
        self.div = div
    def get_divergence(self, peers):
        return self.div

def test_fast_clean_corridor_priority():
    stats = rm.CorridorStats()
    for _ in range(5):
        stats.record("corridor-a", 40, "delivered")
    stats.record("corridor-b", 80, "delivered")
    selector = rm.PathSelector(stats, FakeOracle(1), blend=0.5)
    result = selector.select([("corridor-a", ["p1"]), ("corridor-b", ["p2"])])
    assert result[0] == "corridor-a"

def test_oracle_override_stale_memory():
    stats = rm.CorridorStats()
    stats.record("corridor-a", 40, "delivered")  # only 1 sample, below 3 threshold
    selector = rm.PathSelector(stats, FakeOracle(8), blend=0.5)
    score = selector.score_route("corridor-a", ["p1"])
    assert score < 0.3  # oracle divergence of 8 dominates

def test_healed_corridor_recovery():
    stats = rm.CorridorStats()
    stats.record("corridor-a", 200, "dropped")
    stats.record("corridor-a", 200, "dropped")
    stats.record("corridor-a", 50, "delivered")
    stats.record("corridor-a", 50, "delivered")
    stats.record("corridor-a", 50, "delivered")
    sr = stats.success_rate("corridor-a")
    assert sr > 0.5

def test_blend_refuses_fast_fragile():
    stats = rm.CorridorStats()
    for _ in range(5):
        stats.record("corridor-a", 30, "delivered")
    selector = rm.PathSelector(stats, FakeOracle(9), blend=0.5)
    score_a = selector.score_route("corridor-a", ["p1"])
    assert score_a < 0.5

test_fast_clean_corridor_priority()
test_oracle_override_stale_memory()
test_healed_corridor_recovery()
test_blend_refuses_fast_fragile()
print("route memory: 4/4 passed")
