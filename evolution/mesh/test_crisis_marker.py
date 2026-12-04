from crisis_marker import CrisisMarker, CrisisMarkerVerifier

def test_zero_crisis_sessions():
    c = CrisisMarker([{"locked": False}] * 5, [])
    r = c.evaluate()
    assert not r["crisis"] and r["consecutive_lockouts"] == 0

def test_one_crisis_session():
    c = CrisisMarker([{"locked": True}], [])
    r = c.evaluate()
    assert not r["crisis"]

def test_three_consecutive_triggers_flag():
    c = CrisisMarker([{"locked": True}] * 3, [])
    r = c.evaluate()
    assert r["crisis"] and r["consecutive_lockouts"] == 3

def test_seal_deterministic():
    c = CrisisMarker([{"locked": True}] * 3, [])
    r = c.evaluate()
    s = c.seal(r)
    assert CrisisMarkerVerifier().verify(r, s)
