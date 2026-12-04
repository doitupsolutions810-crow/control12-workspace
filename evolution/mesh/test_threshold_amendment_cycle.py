from threshold_amendment_cycle import ThresholdAmendmentCycle, ThresholdAmendmentCycleVerifier

def test_too_tight_produces_loosening():
    c = ThresholdAmendmentCycle("too_tight", [1, 2], {"sensitivity": 0.5})
    p = c.draft()
    assert p["direction"] == "loosen" and p["new_value"] < p["old_value"]
    assert ThresholdAmendmentCycleVerifier().verify(p, c.seal(p))

def test_too_loose_produces_tightening():
    c = ThresholdAmendmentCycle("too_loose", [1], {"sensitivity": 0.5})
    p = c.draft()
    assert p["direction"] == "tighten" and p["new_value"] > p["old_value"]

def test_split_verdict_produces_none():
    c = ThresholdAmendmentCycle("split", [], {"sensitivity": 0.5})
    assert c.draft() is None

def test_missing_witness_blocks():
    c = ThresholdAmendmentCycle("missing_witness", [1], {"sensitivity": 0.5})
    assert c.draft() is None
