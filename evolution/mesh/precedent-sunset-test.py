import time
from precedent_sunset import PrecedentSunset

NOW = 1700000000  # fixed timestamp

def test_seal_and_active():
    ps = PrecedentSunset()
    ps.seal_verdict("v1", "minimize irreversible freezes", 5, now=NOW)
    status, msg = ps.check_expiry("v1", now=NOW + 1000)
    assert status == "active"
    print("test_seal_and_active passed")

def test_expiry_triggers_relitigation():
    ps = PrecedentSunset()
    ps.seal_verdict("v2", "restrict novel ops", 3, now=NOW)
    status, msg = ps.check_expiry("v2", now=NOW + 91 * 86400)
    assert status == "expired"
    print("test_expiry_triggers_relitigation passed")

def test_renewal_progression():
    ps = PrecedentSunset()
    ps.seal_verdict("v3", "preserve seal reversibility", 4, now=NOW)
    # Expire and renew three times
    for i in range(3):
        t = NOW + (91 + i * 91) * 86400
        ok, msg = ps.renew("v3", f"reaffirmed round {i+1}", 4 + i, now=t)
        assert ok, msg
    p = ps.precedents["v3"]
    assert p["status"] == "permanent"
    assert p["renewals"] == 3
    print("test_renewal_progression passed")

def test_reversal_outranks():
    ps = PrecedentSunset()
    ps.seal_verdict("v4", "allow scoped freezes", 2, now=NOW)
    ok, seal = ps.reverse("v4", "contradicts preamble irreversibility clause", now=NOW + 1000)
    assert ok
    assert ps.precedents["v4"]["status"] == "reversed"
    assert "contradicts" in seal["reason"]
    print("test_reversal_outranks passed")

def test_permanent_never_expires():
    ps = PrecedentSunset()
    ps.seal_verdict("v5", "core principle", 6, now=NOW)
    ps.precedents["v5"]["status"] = "permanent"
    status, msg = ps.check_expiry("v5", now=NOW + 365 * 86400 * 10)
    assert status == "permanent"
    print("test_permanent_never_expires passed")

if __name__ == "__main__":
    test_seal_and_active()
    test_expiry_triggers_relitigation()
    test_renewal_progression()
    test_reversal_outranks()
    test_permanent_never_expires()
    print("ALL PRECEDENT SUNSET TESTS PASSED")
