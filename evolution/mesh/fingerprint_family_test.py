import math, time

class FingerprintFamily:
    def __init__(self, family_id):
        self.family_id = family_id; self.members = []; self.centroid = None
    def add(self, vector):
        self.members.append(vector); self._recompute_centroid()
    def _recompute_centroid(self):
        n = len(self.members)
        self.centroid = [sum(v[i] for v in self.members) / n for i in range(len(self.members[0]))]
    def cosine(self, vector):
        dot = sum(a*b for a,b in zip(self.centroid, vector))
        na = math.sqrt(sum(a*a for a in self.centroid)); nb = math.sqrt(sum(b*b for b in vector))
        return dot/(na*nb) if na and nb else 0.0

class FamilyIndex:
    def __init__(self, threshold=0.6, window_hours=1):
        self.threshold = threshold; self.window_hours = window_hours
        self.families = {}; self.next_id = 0; self.events = []
    def vectorize(self, op_type, reason, peer_prefix):
        import hashlib
        base = hashlib.sha256(f"{op_type}:{reason}".encode()).digest()
        prefix_hash = hashlib.sha256(peer_prefix.encode()).digest()
        vec = [b/255.0 for b in base[:16]]
        pvec = [b/255.0*0.5 for b in prefix_hash[:16]]
        return [a+b for a,b in zip(vec, pvec)]
    def observe(self, op_type, reason, peer_prefix):
        now = time.time()
        self.events = [e for e in self.events if now - e[0] < self.window_hours*3600]
        vec = self.vectorize(op_type, reason, peer_prefix)
        self.events.append((now, op_type, reason, peer_prefix, vec))
        for fam in self.families.values():
            if fam.cosine(vec) >= self.threshold:
                fam.add(vec); return fam.family_id
        fid = f"fam-{self.next_id}"; self.next_id += 1
        f = FingerprintFamily(fid); f.add(vec); self.families[fid] = f; return fid

def test_identical_shapes_cluster():
    idx = FamilyIndex()
    a = idx.observe("forged-cmd", "bad-sig", "peer-a")
    b = idx.observe("forged-cmd", "bad-sig", "peer-a")
    assert a == b and len(idx.families[a].members) == 2

def test_cross_prefix_variant_matches():
    idx = FamilyIndex()
    a = idx.observe("forged-cmd", "bad-sig", "peer-a")
    b = idx.observe("forged-cmd", "bad-sig", "peer-b")
    # same op/reason, different prefix at half weight - should still cluster
    assert a == b

def test_unrelated_op_spawns_new_family():
    idx = FamilyIndex()
    a = idx.observe("forged-cmd", "bad-sig", "peer-a")
    b = idx.observe("backup", "routine", "peer-a")
    assert a != b and len(idx.families) == 2

def test_window_purges_stale():
    idx = FamilyIndex(window_hours=0)  # zero window = everything ages immediately
    idx.observe("forged-cmd", "bad-sig", "peer-a")
    time.sleep(0.01)
    idx.observe("forged-cmd", "bad-sig", "peer-a")
    # events aged out, but family still exists with members
    assert len(idx.events) == 0

def test_status_reports_counts():
    idx = FamilyIndex()
    idx.observe("forged-cmd", "bad-sig", "peer-a")
    idx.observe("forged-cmd", "bad-sig", "peer-a")
    s = idx.status()
    assert list(s.values())[0]["members"] == 2

for fn in [test_identical_shapes_cluster, test_cross_prefix_variant_matches, test_unrelated_op_spawns_new_family, test_window_purges_stale, test_status_reports_counts]:
    fn(); print(fn.__name__, "passed")
