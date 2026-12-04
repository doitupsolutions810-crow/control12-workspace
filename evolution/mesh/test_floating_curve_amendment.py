from floating_curve_amendment import FloatingCurveAmendment, FloatingCurveAmendmentVerifier

def test_stable_history_seals_lock_proposal():
    f = FloatingCurveAmendment([{"rate": 1.0}] * 4, 0.1)
    p = f.propose()
    assert p["type"] == "lock" and FloatingCurveAmendmentVerifier().verify(p, f.seal(p))

def test_volatile_history_seals_float_proposal():
    f = FloatingCurveAmendment([{"rate": 1.0}] * 4, 0.9)
    p = f.propose()
    assert p["type"] == "float" and f.validate_bounds(p)

def test_split_verdict_produces_nothing():
    f = FloatingCurveAmendment([{"rate": 1.0}] * 4, 0.5)
    assert f.propose() is None

def test_insufficient_history_produces_nothing():
    f = FloatingCurveAmendment([{"rate": 1.0}], 0.1)
    assert f.propose() is None
