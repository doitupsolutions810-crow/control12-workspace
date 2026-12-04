from dynasty_certification import DynastyCertification, DynastyCertificationVerifier

def make_trace(n, volatile=False, drift=0.05):
    return {"terms": [{"governance_key": f"k{i}", "volatile": volatile, "drift": drift} for i in range(n)]}

def test_five_term_stabilizer_certifies():
    c = DynastyCertification().evaluate(make_trace(5))
    assert c["certified"] and c["trust_multiplier"] == 1.5

def test_volatile_chain_rejects():
    c = DynastyCertification().evaluate(make_trace(5, volatile=True))
    assert not c["certified"]

def test_later_drift_decertifies_with_seal_preserved():
    cert = DynastyCertification().evaluate(make_trace(5))
    d = DynastyCertification().decertify(cert, 0.3)
    assert d["decertified"] and d["original_seal_preserved"] == cert["seal"]

def test_insufficient_terms_rejects():
    c = DynastyCertification().evaluate(make_trace(3))
    assert not c["certified"]
