import hashlib, json
from collections import defaultdict, Counter


class MeshHealth:
    def __init__(self, repair_callback=None):
        self.peers = {}  # peer_id -> root hash
        self.repair_callback = repair_callback
        self.last_health = None

    def sample(self, peer_roots):
        self.peers = dict(peer_roots)
        if not peer_roots:
            return self._seal("healthy", {})

        counts = Counter(peer_roots.values())
        majority_root, majority_count = counts.most_common(1)[0]
        gaps = {peer_id: 0 for peer_id in peer_roots}

        if majority_count == len(peer_roots):
            health = "healthy"
        elif majority_count > len(peer_roots) / 2:
            # A strict majority indicates one dominant view with lagging peers.
            health = "degraded"
        else:
            # A tied largest group is split-brain, not consensus.
            health = "partitioned"

        result = self._seal(
            health,
            {
                "consensus_root": majority_root,
                "gaps": gaps,
                "peer_count": len(peer_roots),
                "root_groups": dict(counts),
            },
        )
        if health == "partitioned" and self.repair_callback:
            subgroups = defaultdict(list)
            for peer_id, root in peer_roots.items():
                subgroups[root].append(peer_id)
            self.repair_callback(dict(subgroups), majority_root)

        self.last_health = health
        return result

    def _seal(self, health, detail):
        return {"health": health, "detail": detail}
