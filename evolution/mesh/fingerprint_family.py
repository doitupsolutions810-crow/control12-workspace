import hashlib, math, time


class FingerprintFamily:
    def __init__(self, family_id):
        self.family_id = family_id
        self.members = []
        self.centroid = None

    def add(self, vector):
        if self.centroid is not None and len(vector) != len(self.centroid):
            raise ValueError("fingerprint vector dimension mismatch")
        self.members.append(vector)
        self._recompute_centroid()

    def _recompute_centroid(self):
        count = len(self.members)
        self.centroid = [
            sum(vector[index] for vector in self.members) / count
            for index in range(len(self.members[0]))
        ]

    def cosine(self, vector):
        if self.centroid is None or len(vector) != len(self.centroid):
            return 0.0
        dot = sum(left * right for left, right in zip(self.centroid, vector))
        norm_left = math.sqrt(sum(value * value for value in self.centroid))
        norm_right = math.sqrt(sum(value * value for value in vector))
        return dot / (norm_left * norm_right) if norm_left and norm_right else 0.0


class FamilyIndex:
    def __init__(self, threshold=0.6, window_hours=1):
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("threshold must be between 0 and 1")
        self.threshold = threshold
        self.window_hours = max(0.0, float(window_hours))
        self.families = {}
        self.next_id = 0
        self.events = []

    def vectorize(self, op_type, reason, peer_prefix):
        # Center byte features in [-1, 1]. Positive-only bytes create a high
        # cosine baseline that makes unrelated operations look deceptively similar.
        base = hashlib.sha256(f"{op_type}:{reason}".encode()).digest()
        prefix_hash = hashlib.sha256(peer_prefix.encode()).digest()
        operation_vector = [(byte / 127.5) - 1.0 for byte in base[:16]]
        peer_vector = [((byte / 127.5) - 1.0) * 0.5 for byte in prefix_hash[:16]]
        return [operation + peer for operation, peer in zip(operation_vector, peer_vector)]

    def observe(self, op_type, reason, peer_prefix):
        now = time.time()
        window_seconds = self.window_hours * 3600.0
        self.events = [
            event for event in self.events if now - event[0] < window_seconds
        ]
        vec = self.vectorize(op_type, reason, peer_prefix)
        # A zero-sized window intentionally retains no events.
        if window_seconds > 0:
            self.events.append((now, op_type, reason, peer_prefix, vec))

        for family in self.families.values():
            if family.cosine(vec) >= self.threshold:
                family.add(vec)
                return family.family_id

        family_id = f"fam-{self.next_id}"
        self.next_id += 1
        family = FingerprintFamily(family_id)
        family.add(vec)
        self.families[family_id] = family
        return family_id

    def status(self):
        return {
            family_id: {"members": len(family.members), "shape": "centroid"}
            for family_id, family in self.families.items()
        }
