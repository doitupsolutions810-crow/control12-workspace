from federation_simulator import FederationSimulator, MeshState


def test_spawn_clean_mesh():
    sim = FederationSimulator()
    m = sim.spawn("mesh-a")
    assert m.mesh_id == "mesh-a"
    assert m.silence_count == 0
    assert m.seal_chain == []


def test_silence_accumulation():
    sim = FederationSimulator()
    m = sim.spawn("mesh-a")
    m.feed_silence()
    m.feed_silence()
    assert m.silence_count == 2
    assert len(m.seal_chain) == 2


def test_drag_ratio_firing():
    m = MeshState(mesh_id="mesh-a")
    m.feed_amendment_latency(300000)
    m.feed_amendment_latency(300000)
    m.feed_amendment_latency(100)
    assert abs(m.drag_ratio - 2/3) < 1e-9


def test_mixed_drag():
    m = MeshState(mesh_id="mesh-a")
    m.feed_amendment_latency(100)
    m.feed_amendment_latency(300000)
    assert abs(m.drag_ratio - 0.5) < 1e-9


def test_unwitnessed_tracking():
    m = MeshState(mesh_id="mesh-a")
    m.feed_unwitnessed()
    m.feed_unwitnessed()
    m.feed_unwitnessed()
    assert m.unwitnessed_cycles == 3


def test_seal_determinism():
    m1 = MeshState(mesh_id="mesh-a")
    m2 = MeshState(mesh_id="mesh-a")
    m1.feed_silence()
    m2.feed_silence()
    assert m1.seal_chain == m2.seal_chain


def test_state_change_divergence():
    m1 = MeshState(mesh_id="mesh-a")
    m2 = MeshState(mesh_id="mesh-a")
    m1.feed_silence()
    assert m1.state_hash() != m2.state_hash()


def test_hundred_round_survival():
    sim = FederationSimulator()
    for i in range(4):
        sim.spawn(f"mesh-{i}")
    patterns = {
        "mesh-0": lambda m, r: m.feed_silence() if r % 3 == 0 else m.ratify(),
        "mesh-1": lambda m, r: m.feed_unwitnessed() if r % 5 == 0 else m.feed_amendment_latency(50000),
        "mesh-2": lambda m, r: m.feed_amendment_latency(300000) if r % 4 == 0 else m.ratify(),
        "mesh-3": lambda m, r: m.feed_silence() if r % 2 == 0 else m.feed_unwitnessed(),
    }
    seals = []
    for r in range(100):
        for mid, fn in patterns.items():
            fn(sim.meshes[mid], r)
        seals.append(sim.round_seal())
    assert len(seals) == 100
    assert sim.verify_all()
    assert len(set(seals)) == 100


def test_ratification_counts():
    sim = FederationSimulator()
    m = sim.spawn("mesh-a")
    m.ratify()
    m.ratify()
    m.ratify()
    assert m.ratification_count == 3


def test_empty_federation():
    sim = FederationSimulator()
    import hashlib
    assert sim.round_seal() == hashlib.sha256(b"[]").hexdigest()


def test_cross_contamination_rejection():
    sim = FederationSimulator()
    sim.spawn("mesh-a")
    try:
        sim.spawn("mesh-a")
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_negative_latency_rejected():
    m = MeshState(mesh_id="mesh-a")
    try:
        m.feed_amendment_latency(-1)
        assert False, "expected ValueError"
    except ValueError:
        pass


def test_max_latency():
    m = MeshState(mesh_id="mesh-a")
    m.feed_amendment_latency(100)
    m.feed_amendment_latency(500)
    assert m.max_latency == 500


def test_verify_chain():
    m = MeshState(mesh_id="mesh-a")
    m.feed_silence()
    assert m.verify_chain()
