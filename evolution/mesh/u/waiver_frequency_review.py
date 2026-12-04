import hashlib, json

class WaiverRecord:
    def __init__(self, scar_id, module_hash, timestamp):
        self.scar_id = scar_id; self.module_hash = module_hash; self.timestamp = timestamp

class WaiverFrequencyReview:
    def __init__(self, threshold=3):
        self.threshold = threshold
        self.waivers = []
    def record(self, waiver):
        self.waivers.append(waiver)
    def review(self, scar_id):
        count = sum(1 for w in self.waivers if w.scar_id == scar_id)
        if count >= self.threshold:
            return {"scar_id": scar_id, "count": count, "flag": "reclassification", "action": "downgrade_or_escalate"}
        return {"scar_id": scar_id, "count": count, "flag": None}
    def seal(self):
        payload = json.dumps([{"s": w.scar_id, "m": w.module_hash, "t": w.timestamp} for w in self.waivers], sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()
