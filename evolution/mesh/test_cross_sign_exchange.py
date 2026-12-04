import hashlib, json
from cross_sign_exchange import CrossSignExchange, CrossSignVerifier

def test_unanimous_cross_sign_seals_clean():
    ex = CrossSignExchange(["bridge_a", "bridge_b", "bridge_c"])
    collected = ex.collect({"events": [1, 2, 3]})
    receipt = ex.seal(collected)
    assert CrossSignVerifier(ex).verify(receipt, collected)

def test_single_dissent_blocks_composite():
    ex = CrossSignExchange(["bridge_a", "bridge_b"])
    collected = ex.collect({"events": [1]})
    receipt = ex.seal(collected)
    bad = dict(collected); bad["attestations"] = ["bridge_a"]
    assert not CrossSignVerifier(ex).verify(receipt, bad)

def test_forged_log_rejected_at_attestation():
    ex = CrossSignExchange(["bridge_a", "bridge_b"])
    collected = ex.collect({"events": [99]})
    forged = {"log_hash": "0" * 64, "attestations": collected["attestations"]}
    assert not CrossSignVerifier(ex).verify(ex.seal(collected), forged)
