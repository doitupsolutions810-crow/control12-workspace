from preamble import Preamble, AlignmentChecker

PEERS = ["key-1", "key-2", "key-3"]

def test_aligned_amendment():
    p = Preamble("preserve sovereignty", ["minimize_irreversible_authority"], PEERS)
    c = AlignmentChecker(p)
    status, _ = c.check({"intent": "set temporary rate limit"})
    assert status == "aligned"

def test_misaligned_rejected():
    p = Preamble("preserve sovereignty", ["minimize_irreversible_authority"], PEERS)
    c = AlignmentChecker(p)
    status, reason = c.check({"intent": "permanent freeze of peer"})
    assert status == "misaligned" and "minimize_irreversible_authority" in reason

def test_unanimous_quorum():
    p = Preamble("preserve sovereignty", ["minimize_irreversible_authority"], PEERS)
    for k in PEERS:
        p.sign(k)
    assert p.is_ratified()

def test_partial_quorum_fails():
    p = Preamble("preserve sovereignty", ["minimize_irreversible_authority"], PEERS)
    p.sign("key-1")
    assert not p.is_ratified()

if __name__ == "__main__":
    test_aligned_amendment(); test_misaligned_rejected(); test_unanimous_quorum(); test_partial_quorum_fails()
    print("4/4 passed")
