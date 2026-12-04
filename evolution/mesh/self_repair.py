import hashlib, json, time

class AttestEntry:
    def __init__(self, op, data, prev_hash="genesis"):
        self.op, self.data, self.prev_hash = op, data, prev_hash
        self.hash = hashlib.sha256((prev_hash + op + json.dumps(data, sort_keys=True)).encode()).hexdigest()

class AttestPipe:
    def __init__(self):
        self.chain = []
    def seal(self, op, data):
        prev = self.chain[-1].hash if self.chain else "genesis"
        e = AttestEntry(op, data, prev)
        self.chain.append(e)
        return e
    def verify(self):
        for i, e in enumerate(self.chain):
            if e.data is None:
                return False
            prev = self.chain[i-1].hash if i else "genesis"
            expect = hashlib.sha256((prev + e.op + json.dumps(e.data, sort_keys=True)).encode()).hexdigest()
            if e.hash != expect or e.prev_hash != prev:
                return False
        return True
    def root(self):
        return self.chain[-1].hash if self.chain else "genesis"

class SelfRepair:
    def __init__(self, pipe):
        self._pipe = pipe
        self.quarantined = set()
    def quarantine(self, node_id):
        if not self._pipe.verify():
            self.quarantined.add(node_id)
            return True
        return False
    def recover(self, node_id, healthy_pipe):
        if node_id in self.quarantined and healthy_pipe.verify():
            self._pipe.chain = list(healthy_pipe.chain)
            self.quarantined.discard(node_id)
            self._pipe.seal("recovery", {"node": node_id, "root": healthy_pipe.root()})
            return self._pipe.verify()
        return False
