import hashlib, json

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
        prev = self.chain[-1].hash if self.chain else "genesis"
        e = AttestEntry(op, data, prev)
        self.chain.append(e)
        return e
    def verify(self):
        for i, e in enumerate(self.chain):
            if e.data is None:
                return False
            prev = self.chain[i-1].hash if i else "genesis"
            expect = hashlib.sha256(
                (prev + e.op + json.dumps(e.data, sort_keys=True)).encode()
            ).hexdigest()
            if e.hash != expect or e.prev_hash != prev:
                return False
        return True
    def root(self):
        return self.chain[-1].hash if self.chain else "genesis"
    def seal_count(self):
        return len(self.chain)

class GenomeRegistry:
    def __init__(self):
        self.generations = {}  # gen_tag -> {root, seals}
    def register(self, gen_tag, root, seals):
        self.generations[gen_tag] = {"root": root, "seals": seals}
    def get(self, gen_tag):
        return self.generations.get(gen_tag)

class DivergenceDetector:
    def __init__(self, local_pipe, registry):
        self.local = local_pipe
        self.registry = registry
    def gap(self, gen_tag):
        ancestor = self.registry.get(gen_tag)
        if not ancestor:
            return None  # unknown generation
        return max(0, len(ancestor["seals"]) - self.local.seal_count())
    def converged(self, gen_tag):
        return self.gap(gen_tag) == 0

class DivergenceRepair:
    def __init__(self, local_pipe, registry):
        self.local = local_pipe
        self.registry = registry
        self.detector = DivergenceDetector(local_pipe, registry)
    def replay(self, gen_tag):
        ancestor = self.registry.get(gen_tag)
        if not ancestor:
            return False, "unknown generation"
        # seed local with ancestor seals up to current count
        target_seals = ancestor["seals"]
        start = self.local.seal_count()
        for seal in target_seals[start:]:
            if seal.get("data") is None:
                return False, "corrupted intermediate seal"
            self.local.seal(seal["op"], seal["data"])
            if not self.local.verify():
                return False, "replay verification failed"
        if self.local.root() != ancestor["root"]:
            return False, "root mismatch after replay"
        return True, "converged"
    def assess_risk(self, gen_tag, threshold=10):
        g = self.detector.gap(gen_tag)
        if g is None:
            return "unknown"
        if g == 0:
            return "converged"
        if g > threshold:
            return "at-risk"
        return "drifting"
