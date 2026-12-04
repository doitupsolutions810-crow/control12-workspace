import hashlib, json, time

class BootstrapNode:
    def __init__(self, node_id, public_key):
        self.node_id = node_id
        self.public_key = public_key
        self.nonce = hashlib.sha256(f"{node_id}{time.time()}".encode()).hexdigest()

    def request(self):
        return {"node_id": self.node_id, "public_key": self.public_key, "nonce": self.nonce}

class BootstrapResponder:
    def __init__(self, peer_id, governance_key, consensus_root):
        self.peer_id = peer_id
        self.governance_key = governance_key
        self.consensus_root = consensus_root

    def endorse(self, request):
        payload = json.dumps({"root": self.consensus_root, "nonce": request["nonce"], "responder": self.peer_id}, sort_keys=True)
        sig = hashlib.sha256((payload + self.governance_key).encode()).hexdigest()
        return {"root": self.consensus_root, "nonce": request["nonce"], "responder": self.peer_id, "signature": sig}

class BootstrapVerifier:
    def __init__(self, seen_nonces=None):
        self.seen_nonces = seen_nonces or set()

    def verify(self, request, endorsement, expected_root, governance_key):
        if request["nonce"] in self.seen_nonces:
            return False, "replayed-nonce"
        if endorsement["root"] != expected_root:
            return False, "tampered-root"
        if endorsement["nonce"] != request["nonce"]:
            return False, "nonce-mismatch"
        payload = json.dumps({"root": endorsement["root"], "nonce": endorsement["nonce"], "responder": endorsement["responder"]}, sort_keys=True)
        expect_sig = hashlib.sha256((payload + governance_key).encode()).hexdigest()
        if endorsement["signature"] != expect_sig:
            return False, "bad-signature"
        self.seen_nonces.add(request["nonce"])
        return True, "sealed"
