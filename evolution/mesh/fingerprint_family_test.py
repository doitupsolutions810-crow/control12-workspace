import hashlib, math, time


class FingerprintFamily:
    def __init__(self, family_id):
        self.family_id = family_id
        self.members = []
        self.centroid = None

    def add(self, vector):
        self.members.append(vector)
        self._recompute_centroid()

    def _recompute_centroid(self):
        count = len(self.members)
        self.centroid = [
            sum(vector[index] for vector in self.members) / count
            for index in range(len(self.members[0]))
        ]

    def cosine(self, vector):
        dot = sum(left * right for left, right in zip(self.centroid, vector))
        norm_left = math.sqrt(sum(value * value for value in self.centroid))
        norm_right = math.sqrt(sum(value * value for value in vector))
        return dot / (norm_left * norm_right) if norm_left and norm_right else 0.0


class FamilyIndex:
    def __init__(self, threshold=0.6, window_hours=1):
        self.threshold = threshold
        self.window_hours = max(0.0, float(window_hours))
        self.families = {}
        self.next_id = 0
        self.events = []

    def vectorize(self, op_type, reason, peer_prefix):
        base = hashlib.sha256(f"{op_type}:{reason}".encode()).digest()
        prefix_hash = hashlib.sha256(peer_prefix.encode()).digest()
        operation_vector = [(byte / 127.5) - 1.0 for byte in base[:16]]
        peer_vector = [((byte / 127.5) - 1.0) * 0.5 for byte in prefix_hash[:16]]
        return [operation + peer for operation, peer in zip(operation_vector, peer_vector)]

    def observe(self, op_type, reason, peer_prefix):
        now = time.time()
        window_seconds = self.window_hours * 3600.0
        self.events = [event for event in self.events if now - event[0] < window_seconds]
        vector = self.vectorize(op_type, reason, peer_prefix)
        if window_seconds > 0:
            self.events.append((now, op_type, reason, peer_prefix, vector))

        for family in self.families.values():
            if family.cosine(vector) >= self.threshold:
                family.add(vector)
                return family.family_id

        family_id = f"fam-{self.next_id}"
        self.next_id += 1
        family = FingerprintFamily(family_id)
        family.add(vector)
        self.families[family_id] = family
        return family_id


def test_identical_shapes_cluster():
    index = FamilyIndex()
    first = index.observe("forged-cmd", "bad-sig", "peer-a")
    second = index.observe("forged-cmd", "bad-sig", "peer-a")
    assert first == second and len(index.families[first].members) == 2


def test_cross_prefix_variant_matches():
    index = FamilyIndex()
    first = index.observe("forged-cmd", "bad-sig", "peer-a")
    second = index.observe("forged-cmd", "bad-sig", "peer-b")
    assert first == second


def test_unrelated_op_spawns_new_family():
    index = FamilyIndex()
    first = index.observe("forged-cmd", "bad-sig", "peer-a")
    second = index.observe("backup", "routine", "peer-a")
    assert first != second and len(index.families) == 2


def test_window_purges_stale():
    index = FamilyIndex(window_hours=0)
    index.observe("forged-cmd", "bad-sig", "peer-a")
    time.sleep(0.01)
    index.observe("forged-cmd", "bad-sig", "peer-a")
    assert len(index.events) == 0


def test_status_reports_counts():
    index = FamilyIndex()
    index.observe("forged-cmd", "bad-sig", "peer-a")
    index.observe("forged-cmd", "bad-sig", "peer-a")
    status = index.status()
    assert list(status.values())[0]["members"] == 2


for test_fn in [
    test_identical_shapes_cluster,
    test_cross_prefix_variant_matches,
    test_unrelated_op_spawns_new_family,
    test_window_purges_stale,
    test_status_reports_counts,
]:
    test_fn()
    print(test_fn.__name__, "passed")
