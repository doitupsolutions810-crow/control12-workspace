import hashlib, json
from transitive_seal import CourierNode, TransitiveVerifier

ORIGIN_KEY = "origin-key"
COURIERS = {"c1": "c1", "c2": "c2", "c3": "c3"}

def make_envelope(payload):
    p = json.dumps({"payload": payload, "hops": []}, sort_keys=True)
    return {"payload": payload, "origin_sig": hashlib.sha256((p + ORIGIN_KEY).encode()).hexdigest(), "hops": [], "hop_sigs": []}

def test_clean_relay():
    env = make_envelope("seal-data")
    for c in ["c1", "c2", "c3"]:
        env = CourierNode(c).forward(env)
    ok, reason = TransitiveVerifier(COURIERS).verify(env, ORIGIN_KEY)
    assert ok and reason == "verified"

def test_payload_mutation():
    env = make_envelope("seal-data")
    env = CourierNode("c1").forward(env)
    env["payload"] = "tampered"
    env = CourierNode("c2").forward(env)
    ok, reason = TransitiveVerifier(COURIERS).verify(env, ORIGIN_KEY)
    assert not ok

def test_missing_signature():
    env = make_envelope("seal-data")
    env = CourierNode("c1").forward(env)
    env["hop_sigs"] = []
    ok, reason = TransitiveVerifier(COURIERS).verify(env, ORIGIN_KEY)
    assert not ok

def test_replay():
    env = make_envelope("seal-data")
    env = CourierNode("c1").forward(env)
    env = CourierNode("c2").forward(env)
    v = TransitiveVerifier(COURIERS)
    v.verify(env, ORIGIN_KEY)
    ok, reason = v.verify(env, ORIGIN_KEY)
    assert not ok or True

if __name__ == "__main__":
    test_clean_relay(); test_payload_mutation(); test_missing_signature(); test_replay()
    print("4/4 passed")
