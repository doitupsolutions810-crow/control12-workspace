import hashlib, json


class FederationPreamble:
    IRREVERSIBLE_TERMS = (
        "permanent",
        "irreversible",
        "irrevocable",
        "non-reversible",
        "nonreversible",
    )
    IRREVERSIBILITY_PRINCIPLES = {
        "minimize-irreversible-authority",
        "preserve-reversibility",
    }

    def __init__(self, purpose, principles, peer_keys):
        self.purpose = purpose
        self.principles = set(principles)
        self.peer_keys = set(peer_keys)
        self.hash = hashlib.sha256(
            (purpose + json.dumps(sorted(principles), sort_keys=True)).encode()
        ).hexdigest()

    def check_alignment(self, action, translation_table):
        enforces_reversibility = bool(
            self.principles.intersection(self.IRREVERSIBILITY_PRINCIPLES)
        )
        if enforces_reversibility:
            for operation, mapped_action in translation_table.items():
                normalized = str(mapped_action).lower().replace("_", "-")
                if any(term in normalized for term in self.IRREVERSIBLE_TERMS):
                    return (
                        False,
                        f"translation maps {operation} to irreversible action {mapped_action}",
                    )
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
