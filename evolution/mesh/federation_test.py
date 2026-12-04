from federation_preamble import FederationPreamble, FederationAmendment

PEERS_A = {"peer-a1", "peer-a2"}
PEERS_B = {"peer-b1", "peer-b2"}
ALL_PEERS = PEERS_A | PEERS_B

def test_clean_merge():
    preamble = FederationPreamble("shared defense", ["minimize-irreversible-authority"], ALL_PEERS)
    amend = FederationAmendment(preamble)
    for p in ALL_PEERS:
        amend.sign(p)
    assert amend.ratify()

def test_preamble_mismatch():
    preamble = FederationPreamble("shared defense", ["minimize-irreversible-authority"], ALL_PEERS)
    table = {"family-block": "permanent-ban"}
    ok, reason = preamble.check_alignment("freeze", table)
    assert not ok

def test_translation_gap():
    preamble = FederationPreamble("shared defense", ["minimize-irreversible-authority"], ALL_PEERS)
    table = {"family-block": "rate-limit"}
    ok, reason = preamble.check_alignment("freeze", table)
    assert ok

if __name__ == "__main__":
    test_clean_merge(); test_preamble_mismatch(); test_translation_gap()
    print("3/3 passed")
