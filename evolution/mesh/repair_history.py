import json, time

class RepairHistory:
    def __init__(self, path="repair_log.jsonl", suspicion_threshold=3, window_days=7, clean_days=30):
        self.path = path
        self.threshold = suspicion_threshold
        self.window = window_days * 86400
        self.clean_days = clean_days * 86400
        self.events = []
        self.suspicions = set()

    def log_repair(self, subgroup, divergence, trigger):
        event = {"subgroup": subgroup, "divergence": divergence, "trigger": trigger, "ts": time.time()}
        self.events.append(event)
        with open(self.path, "a") as f:
            f.write(json.dumps(event) + "\n")
        self._recompute_suspicions()

    def _recompute_suspicions(self):
        now = time.time()
        counts = {}
        for e in self.events:
            if now - e["ts"] <= self.window:
                counts[e["subgroup"]] = counts.get(e["subgroup"], 0) + 1
        self.suspicions = {sg for sg, c in counts.items() if c >= self.threshold}

    def is_suspicious(self, subgroup):
        return subgroup in self.suspicions

    def lowered_threshold(self, subgroup):
        return 1 if self.is_suspicious(subgroup) else 2

    def clear_if_clean(self, subgroup, last_clean_ts):
        if time.time() - last_clean_ts >= self.clean_days:
            self.suspicions.discard(subgroup)
            return True
        return False

    def load(self):
        try:
            with open(self.path) as f:
                self.events = [json.loads(l) for l in f if l.strip()]
            self._recompute_suspicions()
        except FileNotFoundError:
            self.events = []
