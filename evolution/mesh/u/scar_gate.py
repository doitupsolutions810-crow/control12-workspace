import hashlib, json

class ScarGate:
    def __init__(self, archive):
        self.archive = archive
    def evaluate(self, module_surface_hash, waiver=None):
        matches = self.archive.query(module_surface_hash)
        if not matches:
            return {"status": "pass", "reason": "no matching scar"}
        if waiver and waiver.get("scar_hash") == matches[0].root_cause_hash:
            return {"status": "waived", "scar_id": matches[0].scar_id}
        return {"status": "blocked", "scar_id": matches[0].scar_id, "severity": matches[0].severity}
    def seal(self, result):
        return hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
