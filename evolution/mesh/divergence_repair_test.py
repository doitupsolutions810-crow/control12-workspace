import hashlib, json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from divergence_repair import AttestPipe, GenomeRegistry, DivergenceDetector, DivergenceRepair

def make_ancestor(n):
    pipe = AttestPipe()
    seals = []
    for i in range(n):
        e = pipe.seal(f"op-{i}", {"seq": i, "payload": f"data-{i}"})
        seals.append({"op": e.op, "data": e.data, "hash": e.hash})
    return pipe, seals

def test_clean_convergence():
    ancestor_pipe, seals = make_ancestor(5)
    reg = GenomeRegistry()
    reg.register("gen-1", ancestor_pipe.root(), seals)
    local = AttestPipe()
    # seed local with ancestor seals (cold pipe starts empty)
    for s in seals:
        local.seal(s["op"], s["data"])
    repair = DivergenceRepair(local, reg)
    assert repair.detector.gap("gen-1") == 0
    ok, msg = repair.replay("gen-1")
    assert ok and msg == "converged"
    assert local.verify()
    print("test_clean_convergence passed")

def test_corrupted_intermediate():
    ancestor_pipe, seals = make_ancestor(5)
    seals[2]["data"] = None  # corrupt
    reg = GenomeRegistry()
    reg.register("gen-1", ancestor_pipe.root(), seals)
    local = AttestPipe()
    repair = DivergenceRepair(local, reg)
    ok, msg = repair.replay("gen-1")
    assert not ok and "corrupted" in msg
    print("test_corrupted_intermediate passed")

def test_unknown_generation():
    reg = GenomeRegistry()
    local = AttestPipe()
    repair = DivergenceRepair(local, reg)
    ok, msg = repair.replay("gen-missing")
    assert not ok and "unknown" in msg
    print("test_unknown_generation passed")

def test_risk_threshold():
    ancestor_pipe, seals = make_ancestor(15)
    reg = GenomeRegistry()
    reg.register("gen-1", ancestor_pipe.root(), seals)
    local = AttestPipe()
    for s in seals[:3]:
        local.seal(s["op"], s["data"])
    repair = DivergenceRepair(local, reg)
    assert repair.detector.gap("gen-1") == 12
    assert repair.assess_risk("gen-1") == "at-risk"
    print("test_risk_threshold passed")

if __name__ == "__main__":
    test_clean_convergence()
    test_corrupted_intermediate()
    test_unknown_generation()
    test_risk_threshold()
    print("All 4 divergence-repair tests passed")
