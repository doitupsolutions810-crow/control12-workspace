import hashlib, json

class FederationPreamble:
    def __init__(self, purpose, principles, peer_keys):
        self.purpose = purpose
        self.principles = set(principles)
        self.peer_keys = set(peer_keys)
        self.hash = hashlib.sha256((purpose + json.dumps(sorted(principles), sort_keys=True)).encode()).hexdigest()

    def check_alignment(self, action, translation_table):
        for op, mapped in translation_table.items():
            if mapped in self.principles and "irreversible" in mapped:
                return False, f"translation maps {op} to irreversible action {mapped}"
        return True, "aligned"

class FederationAmendment:
    def __init__(self, preamble):
        self.preamble = preamble
        self.signatures = set()

    def sign(self, peer_key):
        if peer_key in self.preamble.peer_keys:
            self.signatures.add(peer_key)

    def ratify(self):
        return self.signatures == self.preamble.peer_keys
