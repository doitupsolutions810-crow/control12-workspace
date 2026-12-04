from steward_election import Steward, Election

PEERS = ["peer-a", "peer-b", "peer-c"]
SCORES = {"peer-a": 0.85, "peer-b": 0.72, "peer-c": 0.30}

def test_clean_succession():
    e = Election(PEERS, SCORES)
    s = e.elect(2)
    assert s is not None and s.peer_id == "peer-a" and s.active

def test_scope_rejection():
    e = Election(PEERS, SCORES)
    s = e.elect(2)
    ok, reason = s.can_ratify("constitution_amendment")
    assert not ok and "out of scope" in reason

def test_handback():
    e = Election(PEERS, SCORES)
    e.elect(2)
    result = e.check_handback(True)
    assert result == "handback complete" and e.steward is None

def test_low_trust_rejected():
    e = Election(PEERS, SCORES)
    s = e.elect(2)
    assert s.peer_id != "peer-c"

if __name__ == "__main__":
    test_clean_succession(); test_scope_rejection(); test_handback(); test_low_trust_rejected()
    print("4/4 passed")
