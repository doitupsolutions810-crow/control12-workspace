import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

class FakeForecast:
    def __init__(self, projections):
        self.projections = projections
    def project(self):
        return self.projections

class FakeConstitution:
    def __init__(self):
        self.proposals = []
    def propose(self, amendment):
        self.proposals.append(amendment)

class FakeAttest:
    def __init__(self):
        self.seals = []
    def seal(self, op, data):
        self.seals.append((op, data))

def test_threshold_crossing():
    ff = FakeForecast([{'type': 'trust-floor', 'peer': 'b', 'hours_to_event': 6.0}])
    pt = ProbationTrigger(ff, FakeConstitution(), FakeAttest())
    proposals = pt.observe()
    assert len(proposals) == 1 and proposals[0]['peer'] == 'b'
    print("PASS: threshold crossing")

def test_sub_threshold_silence():
    ff = FakeForecast([{'type': 'trust-floor', 'peer': 'b', 'hours_to_event': 20.0}])
    pt = ProbationTrigger(ff, FakeConstitution(), FakeAttest())
    assert len(pt.observe()) == 0
    print("PASS: sub-threshold silence")

def test_duplicate_guard():
    ff = FakeForecast([{'type': 'trust-floor', 'peer': 'b', 'hours_to_event': 6.0}])
    pt = ProbationTrigger(ff, FakeConstitution(), FakeAttest())
    pt.observe(); pt.observe()
    assert len(pt.proposed) == 1
    print("PASS: duplicate-proposal guard")

def test_non_breach_ignored():
    ff = FakeForecast([{'type': 'sunset-reversal', 'amendment': 47, 'hours_to_event': 3.0}])
    pt = ProbationTrigger(ff, FakeConstitution(), FakeAttest())
    assert len(pt.observe()) == 0
    print("PASS: non-breach forecast ignored")

if __name__ == '__main__':
    test_threshold_crossing()
    test_sub_threshold_silence()
    test_duplicate_guard()
    test_non_breach_ignored()
    print("All 4 probation tests passed.")
