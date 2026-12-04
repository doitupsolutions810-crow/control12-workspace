import hashlib, json
from bootstrap_handshake import BootstrapNode, BootstrapResponder, BootstrapVerifier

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

if __name__ == "__main__":
    test_clean_join(); test_tampered_root(); test_forged_key(); test_replay_nonce()
    print("4/4 passed")
