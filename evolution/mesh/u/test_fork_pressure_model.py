from fork_pressure_model import ForkPressureModel

def test_fifty_fifty_inverts():
    m = ForkPressureModel(40)
    r = m.simulate(0.5)
    assert r["inverted"] is True

def test_adoption_recovery_with_scar():
    m = ForkPressureModel(20)
    r = m.simulate_adoption(10)
    assert r["scar_present"] is True and r["composite_final"] > r["local_final"]

def test_isolated_stagnates():
    m = ForkPressureModel(20)
    r = m.simulate(0.0)
    assert r["local_final"] >= 0.3

def test_seal_deterministic():
    m = ForkPressureModel(20)
    r = m.simulate(0.5)
    assert m.seal(r) == m.seal(r)

if __name__ == "__main__":
    test_fifty_fifty_inverts(); test_adoption_recovery_with_scar(); test_isolated_stagnates(); test_seal_deterministic(); print("4/4 green")
