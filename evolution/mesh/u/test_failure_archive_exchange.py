import hashlib, json
from failure_archive_exchange import ScarEntry, FailureArchiveExchange, ArchiveVerifier

def test_dedup_across_federations():
    a = FailureArchiveExchange()
    a.ingest(ScarEntry("s1", "abc", "mesh-a", 1.0))
    a.ingest(ScarEntry("s2", "abc", "mesh-b", 0.8))
    assert len(a.entries) == 1
    assert a.entries[0].severity == 1.0

def test_unique_scar_survives():
    a = FailureArchiveExchange()
    a.ingest(ScarEntry("s1", "abc", "mesh-a", 1.0))
    a.ingest(ScarEntry("s2", "def", "mesh-b", 0.5))
    assert len(a.entries) == 2

def test_tampered_seal_rejected():
    a = FailureArchiveExchange()
    a.ingest(ScarEntry("s1", "abc", "mesh-a", 1.0))
    seal = a.seal()
    a.entries[0].severity = 0.0
    assert not ArchiveVerifier.verify(a, seal)

def test_seal_deterministic():
    a = FailureArchiveExchange(); b = FailureArchiveExchange()
    for x in (a, b):
        x.ingest(ScarEntry("s1", "abc", "mesh-a", 1.0))
    assert a.seal() == b.seal()

if __name__ == "__main__":
    test_dedup_across_federations(); test_unique_scar_survives(); test_tampered_seal_rejected(); test_seal_deterministic(); print("4/4 green")
