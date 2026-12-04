from scar_gate import ScarGate
from failure_archive_exchange import ScarEntry, FailureArchiveExchange

def test_block_without_waiver():
    a = FailureArchiveExchange(); a.ingest(ScarEntry("s1", "abc", "mesh-a", 1.0))
    g = ScarGate(a)
    r = g.evaluate("abc")
    assert r["status"] == "blocked"

def test_waiver_passes():
    a = FailureArchiveExchange(); a.ingest(ScarEntry("s1", "abc", "mesh-a", 1.0))
    g = ScarGate(a)
    r = g.evaluate("abc", waiver={"scar_hash": "abc"})
    assert r["status"] == "waived"

def test_clean_module_passes():
    a = FailureArchiveExchange(); g = ScarGate(a)
    r = g.evaluate("xyz")
    assert r["status"] == "pass"

def test_seal_deterministic():
    a = FailureArchiveExchange(); a.ingest(ScarEntry("s1", "abc", "mesh-a", 1.0))
    g = ScarGate(a)
    r = g.evaluate("abc")
    assert g.seal(r) == g.seal(r)

if __name__ == "__main__":
    test_block_without_waiver(); test_waiver_passes(); test_clean_module_passes(); test_seal_deterministic(); print("4/4 green")
