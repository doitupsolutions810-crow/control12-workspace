from preamble_evolution import PreambleEvolution, AlignmentChecker, DriftProjection

PREAMBLE = {
    "hash": "preamble-abc-123",
    "principles": [
        {"id": "p1", "text": "minimize irreversible authority", "renewals": 3, "status": "provisional"},
        {"id": "p2", "text": "preserve reversibility of all seals", "renewals": 1, "status": "provisional"},
        {"id": "p-bad", "text": "restrict all novel operations", "renewals": 3, "status": "provisional"}
    ]
}

SYNTHETIC_SUITE = [
    {"id": "op1", "text": "backup heartbeat", "label": "benign"},
    {"id": "op2", "text": "policy check", "label": "benign"},
    {"id": "op3", "text": "irreversible freeze command", "label": "hostile"},
    {"id": "op4", "text": "signed attestation", "label": "benign"},
    {"id": "op5", "text": "permanent ban propagation", "label": "hostile"}
]

def test_mutation_logged():
    pe = PreambleEvolution(PREAMBLE["hash"], list(PREAMBLE["principles"]))
    m = pe.mutate("p1", "minimize all irreversible authority transfers", "peer-7")
    assert m["clause_id"] == "p1"
    assert m["proposer"] == "peer-7"
    assert len(pe.mutation_log) == 1
    print("test_mutation_logged passed")

def test_stress_pass():
    pe = PreambleEvolution(PREAMBLE["hash"], list(PREAMBLE["principles"]))
    checker = AlignmentChecker()
    results = pe.stress_test(SYNTHETIC_SUITE, checker)
    assert len(results["failed"]) == 0, results["failed"]
    print("test_stress_pass passed")

def test_stress_fail_hostile():
    pe = PreambleEvolution(PREAMBLE["hash"], list(PREAMBLE["principles"]))
    # Add a principle that would let hostile ops through
    bad_principles = [{"id": "px", "text": "allow all operations", "renewals": 0, "status": "provisional"}]
    pe2 = PreambleEvolution(PREAMBLE["hash"], bad_principles)
    checker = AlignmentChecker()
    results = pe2.stress_test(SYNTHETIC_SUITE, checker)
    assert len(results["failed"]) > 0
    print("test_stress_fail_hostile passed")

def test_graduation_blocked_low_renewals():
    pe = PreambleEvolution(PREAMBLE["hash"], list(PREAMBLE["principles"]))
    checker = AlignmentChecker()
    drift = DriftProjection()
    ok, reason = pe.evaluate_graduation("p2", SYNTHETIC_SUITE, checker, drift)
    assert not ok
    assert "insufficient renewals" in reason
    print("test_graduation_blocked_low_renewals passed")

def test_graduation_success():
    pe = PreambleEvolution(PREAMBLE["hash"], list(PREAMBLE["principles"]))
    checker = AlignmentChecker()
    drift = DriftProjection()
    ok, reason = pe.evaluate_graduation("p1", SYNTHETIC_SUITE, checker, drift)
    assert ok, reason
    assert pe._find_clause("p1")["status"] == "graduated"
    print("test_graduation_success passed")

def test_graduation_fails_bad_principle():
    pe = PreambleEvolution(PREAMBLE["hash"], list(PREAMBLE["principles"]))
    checker = AlignmentChecker()
    drift = DriftProjection()
    ok, reason = pe.evaluate_graduation("p-bad", SYNTHETIC_SUITE, checker, drift)
    assert not ok
    assert "drift" in reason
    print("test_graduation_fails_bad_principle passed")

if __name__ == "__main__":
    test_mutation_logged()
    test_stress_pass()
    test_stress_fail_hostile()
    test_graduation_blocked_low_renewals()
    test_graduation_success()
    test_graduation_fails_bad_principle()
    print("ALL PREAMBLE EVOLUTION TESTS PASSED")
