import hashlib
import hmac
import json

from transitive_seal import CourierNode, TransitiveVerifier

ORIGIN_KEY = "origin-key"
COURIERS = {"c1": "c1", "c2": "c2", "c3": "c3"}


def _sign(payload, key):
    return hmac.new(key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).hexdigest()


def make_envelope(payload):
    canonical = json.dumps(
        {"payload": payload, "hops": []},
        sort_keys=True,
        separators=(",", ":"),
    )
    return {
        "payload": payload,
        "origin_sig": _sign(canonical, ORIGIN_KEY),
        "hops": [],
        "hop_sigs": [],
    }


def test_clean_relay():
    envelope = make_envelope("seal-data")
    for courier in ["c1", "c2", "c3"]:
        envelope = CourierNode(courier).forward(envelope)
    ok, reason = TransitiveVerifier(COURIERS).verify(envelope, ORIGIN_KEY)
    assert ok and reason == "verified"


def test_payload_mutation():
    envelope = CourierNode("c1").forward(make_envelope("seal-data"))
    envelope["payload"] = "tampered"
    envelope = CourierNode("c2").forward(envelope)
    ok, reason = TransitiveVerifier(COURIERS).verify(envelope, ORIGIN_KEY)
    assert not ok and reason == "origin-signature-invalid"


def test_missing_signature():
    envelope = CourierNode("c1").forward(make_envelope("seal-data"))
    envelope["hop_sigs"] = []
    ok, reason = TransitiveVerifier(COURIERS).verify(envelope, ORIGIN_KEY)
    assert not ok and reason == "hop-signature-count-mismatch"


def test_replay():
    envelope = make_envelope("seal-data")
    envelope = CourierNode("c1").forward(envelope)
    envelope = CourierNode("c2").forward(envelope)
    verifier = TransitiveVerifier(COURIERS)
    first_ok, first_reason = verifier.verify(envelope, ORIGIN_KEY)
    second_ok, second_reason = verifier.verify(envelope, ORIGIN_KEY)
    assert first_ok and first_reason == "verified"
    assert not second_ok and second_reason == "replayed-envelope"


if __name__ == "__main__":
    test_clean_relay()
    test_payload_mutation()
    test_missing_signature()
    test_replay()
    print("4/4 passed")
