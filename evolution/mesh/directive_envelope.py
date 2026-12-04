import hashlib, json, time

class Directive:
    def __init__(self, source, intent, payload, expiry, key):
        self.source = source
        self.intent = intent
        self.payload = payload
        self.payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        self.expiry = expiry
        self.key = key
        self.timestamp = time.time()
        self.signature = hashlib.sha256((self.payload_hash + key + str(self.expiry)).encode()).hexdigest()

class DirectiveReceiver:
    def __init__(self, trusted_keys, constitution):
        self.trusted_keys = set(trusted_keys)
        self.constitution = constitution
        self.rejected = []

    def receive(self, directive):
        if directive.expiry < time.time():
            self.rejected.append(("expired", directive))
            return None
        if directive.key not in self.trusted_keys:
            self.rejected.append(("untrusted_key", directive))
            return None
        expected = hashlib.sha256((directive.payload_hash + directive.key + str(directive.expiry)).encode()).hexdigest()
        if expected != directive.signature:
            self.rejected.append(("bad_signature", directive))
            return None
        expected_hash = hashlib.sha256(json.dumps(directive.payload, sort_keys=True).encode()).hexdigest()
        if expected_hash != directive.payload_hash:
            self.rejected.append(("payload_tamper", directive))
            return None
        return self.constitution.receive_amendment(directive)

class Constitution:
    def __init__(self):
        self.pending = []
        self.rejected = []
    def receive_amendment(self, directive):
        self.pending.append(directive)
        return directive
