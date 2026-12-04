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

RATIFICATION_CORPUS = [
    {"tag": "mesh-v1", "verdict": "ratified", "related_principles": ["p1"]},
    {"tag": "mesh-v2", "verdict": "rejected", "related_principles": ["p1", "p-bad"]},
    {"tag": "mesh-v3", "verdict": "rejected", "related_principles": ["p-bad"]},
    {"tag": "mesh-v4", "verdict": "ratified", "related_principles": ["p1"]},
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

def test_ratification_corpus_informs_drift():
    """A principle tied to repeated chamber rejections gets flagged even without 'bad' in its id."""
    pe = PreambleEvolution(PREAMBLE["hash"], list(PREAMBLE["principles"]))
    checker = AlignmentChecker()
    drift = DriftProjection(rejection_rate_threshold=0.5)
    # p1 has 1 rejection out of 3 related transitions = 33%, below threshold -> passes
    ok, reason = pe.evaluate_graduation("p1", SYNTHETIC_SUITE, checker, drift, RATIFICATION_CORPUS)
    assert ok, reason
    # Clone p1 as p-rejected with 2 of 3 rejected -> 67% above threshold -> fails
    pe.principles.append({"id": "p-rejected", "text": "minimize irreversible authority", "renewals": 3, "status": "provisional"})
    corpus = list(RATIFICATION_CORPUS) + [{"tag": "mesh-v5", "verdict": "rejected", "related_principles": ["p-rejected"]}]
    ok2, reason2 = pe.evaluate_graduation("p-rejected", SYNTHETIC_SUITE, checker, drift, corpus)
    assert not ok2
    assert "rejected" in reason2
    print("test_ratification_corpus_informs_drift passed")

if __name__ == "__main__":
    test_mutation_logged()
    test_stress_pass()
    test_stress_fail_hostile()
    test_graduation_blocked_low_renewals()
    test_graduation_success()
    test_graduation_fails_bad_principle()
    test_ratification_corpus_informs_drift()
    print("ALL PREAMBLE EVOLUTION TESTS PASSED")
