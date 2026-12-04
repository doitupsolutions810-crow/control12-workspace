import sys
sys.path.insert(0, "evolution/mesh")
from rehearsal_harness import FakeControl12, RehearsalHarness

class FakePipe:
    def __init__(self):
        self.sealed = []
    def seal(self, op, data):
        self.sealed.append((op, data))

def test_clean_drill():
    pipe = FakePipe()
    harness = RehearsalHarness(["p1", "p2", "p3"], {"p1": 0.9, "p2": 0.7, "p3": 0.5}, pipe)
    c12 = FakeControl12()
    phases, ok = harness.run_drill(c12)
    assert "blackout" in phases[0]
    assert phases[1].startswith("elected:")
    assert "forged-blocked" in phases
    assert phases[-1].startswith("handback:")
    assert ok
    assert any(op == "drill-entry" for op, _ in pipe.sealed)
    assert any(op == "steward-elected" for op, _ in pipe.sealed)
    assert any(op == "steward-dissolved" for op, _ in pipe.sealed)

def test_zero_loss():
    pipe = FakePipe()
    harness = RehearsalHarness(["p1", "p2"], {"p1": 0.8, "p2": 0.6}, pipe)
    phases, ok = harness.run_drill(FakeControl12())
    assert ok
    entry = [d for op, d in pipe.sealed if op == "drill-entry"][-1]
    assert entry["seals_lost"] == 0

if __name__ == "__main__":
    test_clean_drill(); test_zero_loss()
    print("2/2 passed")
