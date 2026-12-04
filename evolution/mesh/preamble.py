import hashlib, json

class Preamble:
    def __init__(self, purpose, principles, peer_keys):
        self.purpose = purpose
        self.principles = list(principles)
        self.peer_keys = set(peer_keys)
        self.purpose_hash = hashlib.sha256(purpose.encode()).hexdigest()
        self.principles_hash = hashlib.sha256(json.dumps(self.principles, sort_keys=True).encode()).hexdigest()
        self.signatures = set()

    def sign(self, key):
        if key in self.peer_keys:
            self.signatures.add(key)

    def is_ratified(self):
        return self.signatures == self.peer_keys

class AlignmentChecker:
    def __init__(self, preamble):
        self.preamble = preamble

    def check(self, amendment):
        intent = amendment.get("intent", "")
        for p in self.preamble.principles:
            if p == "minimize_irreversible_authority" and "permanent" in intent.lower():
                return "misaligned", f"violates {p}"
            if p == "preserve_reversibility" and "irreversible" in intent.lower():
                return "misaligned", f"violates {p}"
        return "aligned", "consistent with preamble"
