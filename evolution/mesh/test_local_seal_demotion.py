from local_seal_demotion import LocalSealDemotion, LocalSealDemotionVerifier

def test_composite_backed_node_passes_full():
    d = LocalSealDemotion()
    assert d.classify({"id": "n1", "composite_receipt": True}) == "full"

def test_local_only_seal_drops_to_advisory():
    d = LocalSealDemotion()
    r = d.demote({"id": "n2", "local_seal_only": True})
    assert r["status"] == "advisory" and r["barred_from_bridge"]
    assert LocalSealDemotionVerifier().verify(r, {"id": "n2"})

def test_node_with_both_keeps_full_status():
    d = LocalSealDemotion()
    assert d.classify({"id": "n3", "composite_receipt": True, "local_seal_only": True}) == "full"

def test_demotion_seals_with_receipt_hash():
    d = LocalSealDemotion()
    r = d.demote({"id": "n4", "local_seal_only": True})
    assert LocalSealDemotionVerifier().verify(r, {"id": "n4"})
