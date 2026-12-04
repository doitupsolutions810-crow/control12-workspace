import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anomaly_index import AnomalyIndex, AnomalyGatedReceiver

class FakeGate:
    def receive(self, op_type, reason, peer_id, payload):
        return True, 'allowed'

def test_three_hit_threshold():
    idx = AnomalyIndex(threshold=3)
    for _ in range(2):
        a, _, _ = idx.is_anomalous('cmd', 'bad-sig', 'peer-a')
        assert not a
    a, fp, count = idx.is_anomalous('cmd', 'bad-sig', 'peer-a')
    assert a and count == 3
    print("PASS: three-hit threshold")

def test_peer_prefix_isolation():
    idx = AnomalyIndex(threshold=3)
    for _ in range(3):
        idx.is_anomalous('cmd', 'bad-sig', 'peer-a')
    a, _, _ = idx.is_anomalous('cmd', 'bad-sig', 'peer-b')
    assert not a, "different prefix must not cross-contaminate"
    print("PASS: peer-prefix isolation")

def test_window_aging():
    idx = AnomalyIndex(window_seconds=1, threshold=3)
    import time
    for _ in range(3):
        idx.is_anomalous('cmd', 'bad-sig', 'peer-a')
    time.sleep(1.1)
    a, _, count = idx.is_anomalous('cmd', 'bad-sig', 'peer-a')
    assert not a and count == 1, "aged events must drop from window"
    print("PASS: window aging")

def test_gated_blocking():
    gate = FakeGate()
    idx = AnomalyIndex(threshold=3)
    wrapped = AnomalyGatedReceiver(gate, idx)
    for _ in range(3):
        wrapped.receive('cmd', 'bad-sig', 'peer-a', {})
    ok, reason = wrapped.receive('cmd', 'bad-sig', 'peer-a', {})
    assert not ok and reason == 'anomaly-instant-deny'
    assert len(wrapped.audit) == 1
    print("PASS: gated blocking with audit seal")

def test_status_snapshot():
    idx = AnomalyIndex()
    idx.is_anomalous('cmd', 'bad-sig', 'peer-a')
    s = idx.status()
    assert s['index_size'] >= 1 and s['recent_denials'] >= 1
    print("PASS: status snapshot")

if __name__ == '__main__':
    test_three_hit_threshold()
    test_peer_prefix_isolation()
    test_window_aging()
    test_gated_blocking()
    test_status_snapshot()
    print("All 5 anomaly tests passed.")
