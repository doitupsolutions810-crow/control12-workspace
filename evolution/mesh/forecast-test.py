import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forecast_engine import ForecastEngine

def test_trust_floor_projection():
    chain = [
        {'peer': 'b', 'op': 'denial', 't': 1, 'denial_rate': 0.5},
        {'peer': 'b', 'op': 'denial', 't': 2, 'denial_rate': 0.6},
        {'peer': 'b', 'op': 'denial', 't': 3, 'denial_rate': 0.7},
    ]
    trust = {'b': 0.45}
    eng = ForecastEngine(chain, trust, [])
    forecasts = eng.project()
    assert any(f['peer'] == 'b' and f['type'] == 'trust-floor' for f in forecasts), "climbing peer must project"
    print("PASS: trust-floor projection")

def test_flat_peer_zero_slope():
    chain = [
        {'peer': 'c', 'op': 'denial', 't': 1, 'denial_rate': 0.3},
        {'peer': 'c', 'op': 'denial', 't': 2, 'denial_rate': 0.3},
        {'peer': 'c', 'op': 'denial', 't': 3, 'denial_rate': 0.3},
    ]
    trust = {'c': 0.5}
    eng = ForecastEngine(chain, trust, [])
    forecasts = eng.project()
    flat = [f for f in forecasts if f['peer'] == 'c']
    assert len(flat) == 0 or flat[0]['hours_to_event'] is None, "genuine zero slope must not false-positive"
    print("PASS: flat-peer zero-slope guard")

def test_sunset_reversal():
    eng = ForecastEngine([], {}, [{'amendment': 47, 'hours_remaining': 7.3}])
    forecasts = eng.project()
    assert any(f['type'] == 'sunset-reversal' and f['amendment'] == 47 for f in forecasts)
    print("PASS: sunset-reversal timing")

def test_clean_peer_silence():
    eng = ForecastEngine([], {'d': 0.8}, [])
    forecasts = eng.project()
    assert len(forecasts) == 0, "clean peer with no history must stay silent"
    print("PASS: clean-peer silence")

def test_render():
    eng = ForecastEngine([], {}, [{'amendment': 47, 'hours_remaining': 7.3}])
    text = eng.render(eng.project())
    assert "Amendment 47" in text
    print("PASS: plain-text render")

if __name__ == '__main__':
    test_trust_floor_projection()
    test_flat_peer_zero_slope()
    test_sunset_reversal()
    test_clean_peer_silence()
    test_render()
    print("All 5 forecast tests passed.")
