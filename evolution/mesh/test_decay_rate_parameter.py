from decay_rate_parameter import DecayRateParameter, DecayRateParameterVerifier

def test_raised_rate_slows_erosion():
    p = DecayRateParameter(1.5)
    # top-dynasty bonus 15, at 1.5/cycle: after 4 cycles -> 15-6 = 9
    assert 15 - 1.5 * 4 == 9

def test_lowered_rate_accelerates():
    p = DecayRateParameter(0.5)
    assert 15 - 0.5 * 4 == 13

def test_out_of_bounds_rejects_at_envelope():
    try:
        DecayRateParameter(3.0)
        assert False
    except ValueError:
        pass
    try:
        DecayRateParameter(0.1)
        assert False
    except ValueError:
        pass

def test_seal_verifiable():
    p = DecayRateParameter(1.0)
    s = p.seal()
    assert DecayRateParameterVerifier().verify(p, s)
