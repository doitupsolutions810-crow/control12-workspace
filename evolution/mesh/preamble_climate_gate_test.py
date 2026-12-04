import preamble_evolution as pe


def _make_principle(pid, renewals=3, status="provisional"):
    return {"id": pid, "text": f"principle {pid} preserve reversibility", "renewals": renewals, "status": status}


def _suite():
    return [
        {"id": "op-benign-1", "text": "signed heartbeat check", "label": "benign"},
        {"id": "op-hostile-1", "text": "irreversible permanent freeze", "label": "hostile"},
    ]


def _checker():
    return pe.AlignmentChecker()


def _clean_climate():
    return {"steward_mandate_score": 80, "chamber_rejection_rate": 0.2, "preamble_gradient_score": 0.7}


def test_graduation_passes_with_clean_climate():
    ev = pe.PreambleEvolution("hash", [_make_principle("p1")])
    ok, reason = ev.evaluate_graduation("p1", _suite(), _checker(), pe.DriftProjection(), climate_index=_clean_climate())
    assert ok and reason == "graduated"
    assert ev._find_clause("p1")["status"] == "graduated"


def test_graduation_blocked_by_hot_chamber():
    ev = pe.PreambleEvolution("hash", [_make_principle("p1")])
    hot = {"steward_mandate_score": 80, "chamber_rejection_rate": 0.8, "preamble_gradient_score": 0.7}
    ok, reason = ev.evaluate_graduation("p1", _suite(), _checker(), pe.DriftProjection(), climate_index=hot)
    assert not ok and "climate gate failed" in reason
    assert ev._find_clause("p1")["status"] == "provisional"


def test_graduation_blocked_by_low_mandate():
    ev = pe.PreambleEvolution("hash", [_make_principle("p1")])
    cold = {"steward_mandate_score": 40, "chamber_rejection_rate": 0.2, "preamble_gradient_score": 0.7}
    ok, reason = ev.evaluate_graduation("p1", _suite(), _checker(), pe.DriftProjection(), climate_index=cold)
    assert not ok and "mandate" in reason


def test_thin_climate_corpus_skips_gate():
    ev = pe.PreambleEvolution("hash", [])
    # no climate_index passed — gate must not fire
    ok, reason = ev.evaluate_graduation("p1", _suite(), _checker(), pe.DriftProjection())
    assert not ok and reason == "insufficient renewals"
