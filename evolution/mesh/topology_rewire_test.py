import sys, time
sys.path.insert(0, "evolution/mesh")
from topology_rewire import RewireRule, PromotionRule
from repair_history import RepairHistory

class FakePipe:
    def __init__(self):
        self.sealed = []
    def seal(self, op, data):
        self.sealed.append((op, data))

def test_demotion():
    pipe = FakePipe()
    rh = RepairHistory(path="/tmp/topo_test.jsonl")
    for _ in range(3):
        rh.log_repair("p-bad", 3, "partition")
    rule = RewireRule(rh, pipe, interval_hours=0)
    changes = rule.run(["p-bad", "p-good"])
    assert changes["p-bad"] < 0
    assert any(op == "topology-rewire" for op, _ in pipe.sealed)

def test_promotion():
    pipe = FakePipe()
    promo = PromotionRule({"p-hero": 35}, pipe)
    w = promo.apply("p-hero", 1.0)
    assert w == 1.5
    assert any(op == "hub-promotion" for op, _ in pipe.sealed)

def test_noop_equal():
    pipe = FakePipe()
    rh = RepairHistory(path="/tmp/topo_test2.jsonl")
    rule = RewireRule(rh, pipe, interval_hours=0)
    changes = rule.run(["p1", "p2"])
    assert changes["p1"] == 0 and changes["p2"] == 0

if __name__ == "__main__":
    test_demotion(); test_promotion(); test_noop_equal()
    print("3/3 passed")
