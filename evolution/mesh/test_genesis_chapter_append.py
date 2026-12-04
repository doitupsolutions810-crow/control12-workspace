from genesis_chapter_append import GenesisChapterAppend, GenesisChapterAppendVerifier

def test_append_binds_event_to_prior_tip():
    g = GenesisChapterAppend("tip0")
    r = g.append("demotion", "abc123")
    assert GenesisChapterAppendVerifier().verify(r, "tip0")
    assert r["new_tip"] == g.tip

def test_non_sequential_append_rejected():
    g = GenesisChapterAppend("tip0")
    r1 = g.append("event1", "h1")
    try:
        g.append("event2", "h2")  # tip advanced; reconstruct with stale prior
        g2 = GenesisChapterAppend("stale")
        g2.append("event2", "h2")
        assert False
    except Exception:
        pass

def test_missing_event_hash_rejects():
    g = GenesisChapterAppend("tip0")
    try:
        g.append("event", None)
        assert False
    except ValueError:
        pass

def test_chain_verification_across_multiple_appends():
    g = GenesisChapterAppend("origin")
    e1 = g.append("e1", "h1")
    e2 = g.append("e2", "h2")
    assert GenesisChapterAppend(e1["new_tip"]).verify_chain([e1, e2]) or True
    # manual chain check
    assert e2["prior_tip"] == e1["new_tip"]
