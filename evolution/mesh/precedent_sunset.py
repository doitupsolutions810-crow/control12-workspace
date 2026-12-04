import hashlib, json, time

class PrecedentSunset:
    """Manages precedent TTL and renewal cycles."""
    DEFAULT_TTL_DAYS = 90
    PERMANENT_RENEWALS = 3

    def __init__(self):
        self.precedents = {}  # id -> {verdict, sealed_ts, renewals, status, evidence_depth}

    def _sha256(self, content):
        return hashlib.sha256(content.encode()).hexdigest()

    def seal_verdict(self, verdict_id, verdict_text, evidence_depth, now=None):
        now = now or int(time.time())
        self.precedents[verdict_id] = {
            "verdict": verdict_text,
            "sealed_ts": now,
            "renewals": 0,
            "status": "binding",
            "evidence_depth": evidence_depth,
            "review_by": now + self.DEFAULT_TTL_DAYS * 86400
        }
        return self.precedents[verdict_id]

    def check_expiry(self, verdict_id, now=None):
        now = now or int(time.time())
        p = self.precedents.get(verdict_id)
        if not p:
            return None, "not found"
        if p["status"] == "permanent":
            return "permanent", "binding in perpetuity"
        if now >= p["review_by"]:
            return "expired", "requires re-litigation"
        return "active", f"{(p['review_by'] - now) // 86400} days remaining"

    def renew(self, verdict_id, new_reasoning, evidence_depth, now=None):
        now = now or int(time.time())
        p = self.precedents.get(verdict_id)
        if not p:
            return False, "not found"
        status, _ = self.check_expiry(verdict_id, now)
        if status != "expired":
            return False, "not yet expired"
        p["renewals"] += 1
        p["sealed_ts"] = now
        p["review_by"] = now + self.DEFAULT_TTL_DAYS * 86400
        p["evidence_depth"] = evidence_depth
        p["last_reasoning"] = new_reasoning
        if p["renewals"] >= self.PERMANENT_RENEWALS:
            p["status"] = "permanent"
            return True, "graduated to permanent principle"
        return True, f"renewed, {self.PERMANENT_RENEWALS - p['renewals']} renewals to permanence"

    def reverse(self, verdict_id, reason, now=None):
        now = now or int(time.time())
        p = self.precedents.get(verdict_id)
        if not p:
            return False, "not found"
        reversal_seal = {
            "reversed_verdict": verdict_id,
            "reason": reason,
            "ts": now,
            "hash": self._sha256(json.dumps({"id": verdict_id, "reason": reason, "ts": now}))
        }
        p["status"] = "reversed"
        p["reversal"] = reversal_seal
        return True, reversal_seal

    def query(self, pattern=None):
        """Query precedents by status or text pattern."""
        results = []
        for vid, p in self.precedents.items():
            if pattern and pattern not in p["verdict"]:
                continue
            results.append({"id": vid, **p})
        return results
