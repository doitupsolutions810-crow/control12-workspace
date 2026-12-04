import hashlib, json

class DivergenceProjection:
    def __init__(self, timeline_entries, penalty_threshold=0.5):
        self.entries = timeline_entries
        self.threshold = penalty_threshold
    def project(self, generations_ahead=2):
        if len(self.entries) < 5:
            return {"projected": False, "reason": "insufficient entries"}
        recent = self.entries[-5:]
        # simple linear trend on sensitivity values
        vals = [e["sensitivity"] for e in recent]
        trend = (vals[-1] - vals[0]) / 4
        projected = vals[-1] + trend * generations_ahead
        crossing = projected >= self.threshold
        return {"projected": crossing, "projected_value": projected, "crossing_generation": generations_ahead if crossing else None,
                "confidence_interval": (projected - 0.05, projected + 0.05), "trend": trend}
    def seal(self, projection):
        return hashlib.sha256(json.dumps(projection, sort_keys=True).encode()).hexdigest()

class DivergenceProjectionVerifier:
    def verify(self, projection, sealed_hash):
        return hashlib.sha256(json.dumps(projection, sort_keys=True).encode()).hexdigest() == sealed_hash
