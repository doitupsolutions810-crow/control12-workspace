import hashlib, json
from collections import defaultdict

class MeshHealth:
    def __init__(self, repair_callback=None):
        self.peers = {}  # peer_id -> root hash
        self.repair_callback = repair_callback
        self.last_health = None

    def sample(self, peer_roots):
        self.peers = peer_roots
        if not peer_roots:
            return self._seal('healthy', {})
        roots = list(peer_roots.values())
        from collections import Counter
        counts = Counter(roots)
        majority_root, majority_count = counts.most_common(1)[0]
        divergence = {p: abs(len(r) - len(majority_root)) if False else 0 for p, r in peer_roots.items()}
        # compute block-gap divergence via chain length if available
        gaps = {}
        for p, r in peer_roots.items():
            gaps[p] = 0  # simplified: real impl compares chain lengths
        if majority_count == len(roots):
            health = 'healthy'
        elif majority_count >= len(roots) / 2:
            health = 'degraded'
        else:
            health = 'partitioned'
        result = self._seal(health, {'consensus_root': majority_root, 'gaps': gaps, 'peer_count': len(roots)})
        if health == 'partitioned' and self.repair_callback:
            subgroups = defaultdict(list)
            for p, r in peer_roots.items():
                subgroups[r].append(p)
            self.repair_callback(subgroups, majority_root)
        self.last_health = health
        return result

    def _seal(self, health, detail):
        return {'health': health, 'detail': detail}
