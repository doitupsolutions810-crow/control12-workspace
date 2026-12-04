from divergence_projection import DivergenceProjection, DivergenceProjectionVerifier

def make_entries(vals):
    return [{"sensitivity": v} for v in vals]

def test_trending_tight_mesh_triggers_warning():
    p = DivergenceProjection(make_entries([0.1, 0.2, 0.3, 0.4, 0.5]))
    r = p.project()
    assert r["projected"]

def test_stable_mesh_produces_none():
    p = DivergenceProjection(make_entries([0.3, 0.3, 0.3, 0.3, 0.3]))
    r = p.project()
    assert not r["projected"]

def test_fewer_than_five_entries_refuses():
    p = DivergenceProjection(make_entries([0.1, 0.2, 0.3]))
    r = p.project()
    assert not r["projected"] and r["reason"] == "insufficient entries"

def test_seal_deterministic():
    p = DivergenceProjection(make_entries([0.1, 0.2, 0.3, 0.4, 0.5]))
    r = p.project()
    s = p.seal(r)
    assert DivergenceProjectionVerifier().verify(r, s)
    assert DivergenceProjection(make_entries([0.1, 0.2, 0.3, 0.4, 0.5])).seal(r) == s
