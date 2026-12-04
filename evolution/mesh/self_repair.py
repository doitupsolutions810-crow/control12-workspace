import hashlib, json, time


class AttestEntry:
    def __init__(self, op, data, prev_hash="genesis"):
        self.op, self.data, self.prev_hash = op, data, prev_hash
        self.hash = hashlib.sha256(
            (prev_hash + op + json.dumps(data, sort_keys=True)).encode()
        ).hexdigest()


class AttestPipe:
    def __init__(self):
        self.chain = []

    def seal(self, op, data):
        previous = self.chain[-1].hash if self.chain else "genesis"
        entry = AttestEntry(op, data, previous)
        self.chain.append(entry)
        return entry

    def verify(self):
        for index, entry in enumerate(self.chain):
            if entry.data is None:
                return False
            previous = self.chain[index - 1].hash if index else "genesis"
            expected = hashlib.sha256(
                (previous + entry.op + json.dumps(entry.data, sort_keys=True)).encode()
            ).hexdigest()
            if entry.hash != expected or entry.prev_hash != previous:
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
        # An empty chain verifies vacuously but cannot serve as a recovery source.
        if (
            node_id not in self.quarantined
            or not healthy_pipe.chain
            or not healthy_pipe.verify()
        ):
            return False

        self._pipe.chain = list(healthy_pipe.chain)
        self.quarantined.discard(node_id)
        self._pipe.seal("recovery", {"node": node_id, "root": healthy_pipe.root()})
        return self._pipe.verify()
