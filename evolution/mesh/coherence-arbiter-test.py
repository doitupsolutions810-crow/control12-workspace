import coherence_arbiter as ca


def test_trust_wins_deeper_history():
    store = ca.PrecedentStore()
    arbiter = ca.CoherenceArbiter(store)
    conflict = {
        "id": "c-1",
        "organs": {
            "trust": {"seals": 10, "recency_hours": 2, "independent_verifications": 4},
            "route_memory": {"seals": 3, "recency_hours": 1, "independent_verifications": 1},
        },
    }
    verdict = arbiter.arbitrate(conflict)
    assert verdict["winner"] == "trust"
    assert verdict["type"] == "binding"


def test_anomaly_overrides_on_recurrence():
    store = ca.PrecedentStore()
    arbiter = ca.CoherenceArbiter(store)
    conflict = {
        "id": "c-2",
        "organs": {
            "anomaly": {"seals": 5, "recency_hours": 1, "independent_verifications": 3},
            "route_memory": {"seals": 5, "recency_hours": 100, "independent_verifications": 0},
        },
    }
    verdict = arbiter.arbitrate(conflict)
    assert verdict["winner"] == "anomaly"


def test_three_way_tie_escalates():
    store = ca.PrecedentStore()
    arbiter = ca.CoherenceArbiter(store)
    conflict = {
        "id": "c-3",
        "organs": {
            "trust": {"seals": 2, "recency_hours": 100, "independent_verifications": 0},
            "anomaly": {"seals": 2, "recency_hours": 100, "independent_verifications": 0},
            "route_memory": {"seals": 2, "recency_hours": 100, "independent_verifications": 0},
        },
    }
    verdict = arbiter.arbitrate(conflict)
    assert verdict["type"] == "escalated"
    assert verdict["winner"] is None


test_trust_wins_deeper_history()
test_anomaly_overrides_on_recurrence()
test_three_way_tie_escalates()
print("coherence arbiter: 3/3 passed")
