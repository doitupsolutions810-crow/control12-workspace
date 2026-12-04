import hashlib, json, time, sys
sys.path.insert(0, "evolution/mesh")
from anomaly_sync import FingerprintSync

class FakePipe:
    def __init__(self):
        self.sealed = []
    def seal(self, op, data):
        self.sealed.append((op, data))

def sign(issuer, payload):
    return hashlib.sha256((issuer + json.dumps(payload, sort_keys=True)).encode()).hexdigest()[:16]

def test_valid_merge():
    pipe = FakePipe()
    sync = FingerprintSync(["peer-a", "peer-b"], pipe)
    now = time.time()
    payload = {"shape": "forged-cmd", "hits": 2, "first_seen": now, "issuer": "peer-a"}
    assert sync.ingest("peer-a", sign("peer-a", payload), "forged-cmd", 2, now)
    payload2 = {"shape": "forged-cmd", "hits": 3, "first_seen": now, "issuer": "peer-b"}
    assert sync.ingest("peer-b", sign("peer-b", payload2), "forged-cmd", 3, now)
    assert sync.received[("forged-cmd", "peer-a")]["hits"] == 2
    assert sync.received[("forged-cmd", "peer-b")]["hits"] == 3
    assert any(op == "anomaly-shared" for op, _ in pipe.sealed)

def test_bad_signature():
    pipe = FakePipe()
    sync = FingerprintSync(["peer-a"], pipe)
    now = time.time()
    assert not sync.ingest("peer-a", "deadbeef", "forged-cmd", 1, now)
    assert any(op == "anomaly-sync-rejected" for op, _ in pipe.sealed)

def test_stale_drop():
    pipe = FakePipe()
    sync = FingerprintSync(["peer-a"], pipe)
    old = time.time() - 7200
    payload = {"shape": "forged-cmd", "hits": 1, "first_seen": old, "issuer": "peer-a"}
    assert not sync.ingest("peer-a", sign("peer-a", payload), "forged-cmd", 1, old)
    assert any(op == "anomaly-sync-dropped" for op, _ in pipe.sealed)

def test_duplicate_no_doublecount():
    pipe = FakePipe()
    sync = FingerprintSync(["peer-a"], pipe)
    now = time.time()
    payload = {"shape": "forged-cmd", "hits": 2, "first_seen": now, "issuer": "peer-a"}
    sync.ingest("peer-a", sign("peer-a", payload), "forged-cmd", 2, now)
    sync.ingest("peer-a", sign("peer-a", payload), "forged-cmd", 2, now)
    assert sync.received[("forged-cmd", "peer-a")]["hits"] == 4

if __name__ == "__main__":
    test_valid_merge(); test_bad_signature(); test_stale_drop(); test_duplicate_no_doublecount()
    print("4/4 passed")
