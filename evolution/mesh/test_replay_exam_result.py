from replay_exam_result import ReplayExamResult, ReplayExamResultVerifier

def test_full_replay_boosts_score():
    r = ReplayExamResult("n1").evaluate([1, 2, 3], 3)
    assert r["completeness"] == 1.0 and r["fidelity_bonus"] == 0.1

def test_partial_replay_lands_neutral():
    r = ReplayExamResult("n2").evaluate([1, 2], 4)
    assert r["completeness"] == 0.5 and r["fidelity_bonus"] == 0.0

def test_skipped_replay_blocked():
    r = ReplayExamResult("n3").evaluate([], 5)
    assert r["completeness"] == 0.0

def test_seal_verifiable():
    res = ReplayExamResult("n1").evaluate([1, 2], 2)
    s = ReplayExamResult("n1").seal(res)
    assert ReplayExamResultVerifier().verify(res, s)
