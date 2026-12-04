from waiver_frequency_review import WaiverRecord, WaiverFrequencyReview

def test_two_waivers_quiet():
    r = WaiverFrequencyReview()
    r.record(WaiverRecord("s1", "m1", 1)); r.record(WaiverRecord("s1", "m2", 2))
    assert r.review("s1")["flag"] is None

def test_third_waiver_triggers():
    r = WaiverFrequencyReview()
    for i in range(3): r.record(WaiverRecord("s1", f"m{i}", i))
    res = r.review("s1")
    assert res["flag"] == "reclassification" and res["count"] == 3

def test_seal_deterministic():
    r = WaiverFrequencyReview(); r.record(WaiverRecord("s1", "m1", 1))
    assert r.seal() == r.seal()

if __name__ == "__main__":
    test_two_waivers_quiet(); test_third_waiver_triggers(); test_seal_deterministic(); print("3/3 green")
