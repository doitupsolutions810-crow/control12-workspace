import hashlib, json, time

class FingerprintSync:
    def __init__(self, pinned_keys, pipe, window_seconds=3600):
        self.pinned_keys = set(pinned_keys)
        self._pipe = pipe
        self.window = window_seconds
        self.received = {}  # (shape, issuer) -> {hits, first_seen}

    def _verify_sig(self, issuer, signature, payload):
        return issuer in self.pinned_keys and signature == hashlib.sha256((issuer + json.dumps(payload, sort_keys=True)).encode()).hexdigest()[:16]

    def ingest(self, issuer, signature, shape, hits, first_seen):
        payload = {"shape": shape, "hits": hits, "first_seen": first_seen, "issuer": issuer}
        if not self._verify_sig(issuer, signature, payload):
            self._pipe.seal("anomaly-sync-rejected", {"issuer": issuer, "reason": "bad-signature"})
            return False
        age = time.time() - first_seen
        if age > self.window:
            self._pipe.seal("anomaly-sync-dropped", {"shape": shape, "reason": "stale-window"})
            return False
        key = (shape, issuer)
        if key in self.received:
            self.received[key]["hits"] += hits  # additive merge, no double-count of issuer
        else:
            self.received[key] = {"hits": hits, "first_seen": first_seen}
        self._pipe.seal("anomaly-shared", {"shape": shape, "issuer": issuer, "hits": self.received[key]["hits"]})
        return True

    def status(self):
        return {"shared_count": len(self.received), "recent": list(self.received.items())[-3:]}
