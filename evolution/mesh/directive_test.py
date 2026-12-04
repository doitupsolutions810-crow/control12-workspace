import time, hashlib, json
from directive_envelope import Directive, DirectiveReceiver, Constitution

TRUSTED = "gov-key-1"
UNTRUSTED = "attacker-key"

def make_directive(key=TRUSTED, payload=None, expiry=None, tamper=False):
    payload = payload or {"action": "set_rate_limit", "value": 100}
    d = Directive("CONTROL12", "policy", payload, expiry or (time.time() + 3600), key)
    if tamper:
        d.payload = {"action": "set_rate_limit", "value": 1}
    return d

def test_valid_directive():
    c = Constitution()
    r = DirectiveReceiver([TRUSTED], c)
    d = make_directive()
    result = r.receive(d)
    assert result is not None and len(c.pending) == 1

def test_expired_rejected():
    c = Constitution()
    r = DirectiveReceiver([TRUSTED], c)
    d = make_directive(expiry=time.time() - 100)
    assert r.receive(d) is None and len(r.rejected) == 1

def test_forged_signature_rejected():
    c = Constitution()
    r = DirectiveReceiver([TRUSTED], c)
    d = make_directive(tamper=True)
    assert r.receive(d) is None

def test_untrusted_key_blocked():
    c = Constitution()
    r = DirectiveReceiver([TRUSTED], c)
    d = make_directive(key=UNTRUSTED)
    assert r.receive(d) is None

def test_payload_tamper_caught():
    c = Constitution()
    r = DirectiveReceiver([TRUSTED], c)
    d = make_directive()
    d.payload_hash = "corrupted"
    assert r.receive(d) is None

if __name__ == "__main__":
    test_valid_directive(); test_expired_rejected(); test_forged_signature_rejected()
    test_untrusted_key_blocked(); test_payload_tamper_caught()
    print("5/5 passed")
