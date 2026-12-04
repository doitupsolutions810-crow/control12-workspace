import hashlib, json
from bootstrap_handshake import BootstrapNode, BootstrapResponder, BootstrapVerifier, GenerationRegistry

def test_clean_join():
    node = BootstrapNode("node-new", "key-new")
    req = node.request()
    responder = BootstrapResponder("peer-1", "gov-key", "root-abc")
    endorsement = responder.endorse(req)
    v = BootstrapVerifier()
    ok, reason = v.verify(req, endorsement, "root-abc", "gov-key")
    assert ok and reason == "sealed"

def test_tampered_root():
    node = BootstrapNode("node-new", "key-new")
    req = node.request()
    responder = BootstrapResponder("peer-1", "gov-key", "root-abc")
    endorsement = responder.endorse(req)
    endorsement["root"] = "root-evil"
    v = BootstrapVerifier()
    ok, reason = v.verify(req, endorsement, "root-abc", "gov-key")
    assert not ok and reason == "bad-signature"

def test_forged_key():
    node = BootstrapNode("node-new", "key-new")
    req = node.request()
    responder = BootstrapResponder("peer-1", "gov-key", "root-abc")
    endorsement = responder.endorse(req)
    v = BootstrapVerifier()
    ok, reason = v.verify(req, endorsement, "root-abc", "wrong-gov-key")
    assert not ok and reason == "bad-signature"

def test_replay_nonce():
    node = BootstrapNode("node-new", "key-new")
    req = node.request()
    responder = BootstrapResponder("peer-1", "gov-key", "root-abc")
    endorsement = responder.endorse(req)
    v = BootstrapVerifier()
    v.verify(req, endorsement, "root-abc", "gov-key")
    ok, reason = v.verify(req, endorsement, "root-abc", "gov-key")
    assert not ok and reason == "replayed-nonce"

def test_historical_generation_fetch():
    registry = GenerationRegistry()
    registry.register("genome-v1", "root-v1", "preamble-v1")
    registry.register("genome-v2", "root-v2", "preamble-v2")
    node = BootstrapNode("node-new", "key-new")
    req = node.request(generation="genome-v1")
    responder = BootstrapResponder("peer-1", "gov-key", "root-v2", {"genome-v1": "root-v1", "genome-v2": "root-v2"})
    endorsement = responder.endorse(req)
    v = BootstrapVerifier()
    ok, reason = v.verify(req, endorsement, "root-v1", "gov-key")
    assert ok and reason == "sealed"
    assert endorsement["generation"] == "genome-v1"
    assert endorsement["root"] == "root-v1"

def test_unknown_generation_rejected():
    node = BootstrapNode("node-new", "key-new")
    req = node.request(generation="genome-missing")
    responder = BootstrapResponder("peer-1", "gov-key", "root-abc", {"genome-v1": "root-v1"})
    endorsement = responder.endorse(req)
    assert endorsement["error"] == "unknown-generation"

def test_generation_diff():
    registry = GenerationRegistry()
    registry.register("genome-v1", "root-v1", "preamble-v1")
    registry.register("genome-v2", "root-v2", "preamble-v1")
    d = registry.diff("genome-v1", "genome-v2")
    assert d["root_changed"] is True
    assert d["preamble_changed"] is False

if __name__ == "__main__":
    test_clean_join(); test_tampered_root(); test_forged_key(); test_replay_nonce()
    test_historical_generation_fetch(); test_unknown_generation_rejected(); test_generation_diff()
    print("7/7 passed")
