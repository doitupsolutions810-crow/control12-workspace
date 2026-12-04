import courier_election as ce

def test_clean_rotation():
    election = ce.CourierElection({"peer-a": 0.9, "peer-b": 0.8, "peer-c": 0.7, "peer-d": 0.3})
    couriers = election.elect()
    assert couriers == ["peer-a", "peer-b", "peer-c"]
    assert "peer-d" not in couriers

def test_mid_handoff_failure():
    election = ce.CourierElection({"peer-a": 0.9, "peer-b": 0.8, "peer-c": 0.7})
    election.elect()
    failover = ce.CourierFailover(election)
    next_c = failover.on_courier_failure("peer-a", {"id": "seal-1"})
    assert next_c == "peer-b"
    assert {"seal": {"id": "seal-1"}, "courier": "peer-b", "reason": "courier-failed", "from": "peer-a"} in failover.pending_seals

def test_trust_floor_strip():
    election = ce.CourierElection({"peer-a": 0.9, "peer-b": 0.8, "peer-c": 0.7})
    election.elect()
    stripped = election.strip("peer-b")
    assert stripped is True
    assert "peer-b" not in election.active_couriers
    assert len(election.active_couriers) == 2

test_clean_rotation()
test_mid_handoff_failure()
test_trust_floor_strip()
print("courier election: 3/3 passed")
