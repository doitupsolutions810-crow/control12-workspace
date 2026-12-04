import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from probation_trigger import ProbationTrigger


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
    forecast = FakeForecast([{"type": "trust-floor", "peer": "b", "hours_to_event": 6.0}])
    trigger = ProbationTrigger(forecast, FakeConstitution(), FakeAttest())
    proposals = trigger.observe()
    assert len(proposals) == 1 and proposals[0]["peer"] == "b"
    print("PASS: threshold crossing")


def test_sub_threshold_silence():
    forecast = FakeForecast([{"type": "trust-floor", "peer": "b", "hours_to_event": 20.0}])
    trigger = ProbationTrigger(forecast, FakeConstitution(), FakeAttest())
    assert len(trigger.observe()) == 0
    print("PASS: sub-threshold silence")


def test_duplicate_guard():
    forecast = FakeForecast([{"type": "trust-floor", "peer": "b", "hours_to_event": 6.0}])
    trigger = ProbationTrigger(forecast, FakeConstitution(), FakeAttest())
    trigger.observe()
    trigger.observe()
    assert len(trigger.proposed) == 1
    print("PASS: duplicate-proposal guard")


def test_non_breach_ignored():
    forecast = FakeForecast([{"type": "sunset-reversal", "amendment": 47, "hours_to_event": 3.0}])
    trigger = ProbationTrigger(forecast, FakeConstitution(), FakeAttest())
    assert len(trigger.observe()) == 0
    print("PASS: non-breach forecast ignored")


if __name__ == "__main__":
    test_threshold_crossing()
    test_sub_threshold_silence()
    test_duplicate_guard()
    test_non_breach_ignored()
    print("All 4 probation tests passed.")
