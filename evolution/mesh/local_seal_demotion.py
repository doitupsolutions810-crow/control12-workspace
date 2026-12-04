import hashlib, json

class LocalSealDemotion:
    def __init__(self, composite_receipt_required=True):
        self.required = composite_receipt_required
    def classify(self, node):
        if node.get("composite_receipt"):
            return "full"
        if node.get("local_seal_only"):
            return "advisory"
        return "unclassified"
    def demote(self, node):
        status = self.classify(node)
        return {"node": node.get("id"), "status": status, "barred_from_bridge": status == "advisory", "seal": hashlib.sha256(json.dumps({"node": node.get("id"), "status": status}, sort_keys=True).encode()).hexdigest()}

class LocalSealDemotionVerifier:
    def verify(self, demotion, node):
        expected = hashlib.sha256(json.dumps({"node": node.get("id"), "status": demotion["status"]}, sort_keys=True).encode()).hexdigest()
        return demotion["seal"] == expected
