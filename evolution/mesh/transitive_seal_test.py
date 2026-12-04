"""Tests for TransitiveSeal."""
from transitive_seal import SealEnvelope, CourierNode, TransitiveVerifier


def test_clean_three_hop_relay():
    env = SealEnvelope(origin_id="mesh-a", payload_hash="abc123", nonce="n1")
    c1 = CourierNode("c1", "key1")
    c2 = CourierNode("c2", "key2")
    c3 = CourierNode("c3", "key3")
    env = c1.forward(env)
    env = c2.forward(env)
    env = c3.forward(env)
    v = TransitiveVerifier()
    assert v.verify(env, 3) is True
    assert v.detect_mutation(env, "abc123") is False


def test_payload_mutation_caught():
    env = SealEnvelope(origin_id="mesh-a", payload_hash="abc123", nonce="n2")
    c1 = CourierNode("c1", "key1")
    env = c1.forward(env)
    env.payload_hash = "tampered"
    v = TransitiveVerifier()
    assert v.detect_mutation(env, "abc123") is True


def test_replay_blocked():
    env = SealEnvelope(origin_id="mesh-a", payload_hash="abc", nonce="n3")
    c1 = CourierNode("c1", "key1")
    c1.forward(env)
    try:
        c1.forward(env)
        assert False, "should have raised"
    except ValueError:
        pass


def test_missing_hop_signature_fails():
    env = SealEnvelope(origin_id="mesh-a", payload_hash="abc", nonce="n4")
    c1 = CourierNode("c1", "key1")
    env = c1.forward(env)
    v = TransitiveVerifier()
    assert v.verify(env, 2) is False  # expected 2 hops, only 1 present
