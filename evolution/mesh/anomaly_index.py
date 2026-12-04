import time, hashlib
from collections import defaultdict

class AnomalyIndex:
    def __init__(self, window_seconds=3600, threshold=3):
        self.window = window_seconds
        self.threshold = threshold
        self.events = defaultdict(list)  # fingerprint -> [timestamps]

    def _fingerprint(self, op_type, reason, peer_id):
        # Use the complete peer identity; shared short prefixes must not merge peers.
        raw = f"{op_type}|{reason}|{peer_id}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def record(self, op_type, reason, peer_id):
        fp = self._fingerprint(op_type, reason, peer_id)
        now = time.time()
        self.events[fp] = [t for t in self.events[fp] if now - t < self.window]
        self.events[fp].append(now)
        return fp, len(self.events[fp])

    def is_anomalous(self, op_type, reason, peer_id):
        fp, count = self.record(op_type, reason, peer_id)
        return count >= self.threshold, fp, count

    def status(self):
        now = time.time()
        active = {fp: len([t for t in ts if now - t < self.window])
                  for fp, ts in self.events.items()}
        return {'index_size': len(active), 'active_fingerprints': active,
                'recent_denials': sum(1 for c in active.values() if c > 0)}

class AnomalyGatedReceiver:
    def __init__(self, trust_gate, index):
        self.trust_gate = trust_gate
        self.index = index
        self.audit = []

    def receive(self, op_type, reason, peer_id, payload):
        anomalous, fp, count = self.index.is_anomalous(op_type, reason, peer_id)
        if anomalous:
            # Seal the transition into the denied state once per active fingerprint window.
            if count == self.index.threshold:
                self.audit.append({'seal': 'instant-deny', 'fp': fp, 'count': count, 'peer': peer_id})
            return False, 'anomaly-instant-deny'
        return self.trust_gate.receive(op_type, reason, peer_id, payload)
