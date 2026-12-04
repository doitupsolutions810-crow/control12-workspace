import hashlib, json, time

class Directive:
    def __init__(self, source, intent, payload, expiry, key, genome_tag=None):
        self.source = source
        self.intent = intent
        self.payload = payload
        self.payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        self.expiry = expiry
        self.key = key
        self.genome_tag = genome_tag
        self.timestamp = time.time()
        self.signature = hashlib.sha256((self.payload_hash + key + str(self.expiry) + str(genome_tag or "")).encode()).hexdigest()

class DirectiveReceiver:
    def __init__(self, trusted_keys, constitution, genome_registry=None):
        self.trusted_keys = set(trusted_keys)
        self.constitution = constitution
        self.genome_registry = genome_registry
        self.rejected = []

    def receive(self, directive):
        if directive.expiry < time.time():
            self.rejected.append(("expired", directive))
            return None
        if directive.key not in self.trusted_keys:
            self.rejected.append(("untrusted_key", directive))
            return None
        expected = hashlib.sha256((directive.payload_hash + directive.key + str(directive.expiry) + str(directive.genome_tag or "")).encode()).hexdigest()
        if expected != directive.signature:
            self.rejected.append(("bad_signature", directive))
            return None
        expected_hash = hashlib.sha256(json.dumps(directive.payload, sort_keys=True).encode()).hexdigest()
        if expected_hash != directive.payload_hash:
            self.rejected.append(("payload_tamper", directive))
            return None
        if directive.genome_tag and self.genome_registry:
            if not self.genome_registry.has_tag(directive.genome_tag):
                self.rejected.append(("unknown_genome_tag", directive))
                return None
            directive.payload["pinned_root"] = self.genome_registry.root_for(directive.genome_tag)
        return self.constitution.receive_amendment(directive)

class Constitution:
    def __init__(self):
        self.pending = []
        self.rejected = []
        self.ratified_tags = []
    def receive_amendment(self, directive):
        if directive.genome_tag:
            self.ratified_tags.append(directive.genome_tag)
        self.pending.append(directive)
        return directive

class GenomeRegistry:
    def __init__(self):
        self.tags = {}
    def register(self, tag, root_hash):
        self.tags[tag] = root_hash
    def has_tag(self, tag):
        return tag in self.tags
    def root_for(self, tag):
        return self.tags.get(tag)

def test_tag_pinned_directive_ratifies():
    reg = GenomeRegistry()
    reg.register("mesh-7de542291", "root-abc-123")
    const = Constitution()
    receiver = DirectiveReceiver(["gov-key"], const, reg)
    d = Directive("control12", "pin-genome", {"action": "ratify"}, time.time() + 3600, "gov-key", "mesh-7de542291")
    result = receiver.receive(d)
    assert result is not None
    assert "mesh-7de542291" in const.ratified_tags
    assert const.pending[0].payload["pinned_root"] == "root-abc-123"
    return "pass"

def test_unknown_tag_rejected():
    reg = GenomeRegistry()
    const = Constitution()
    receiver = DirectiveReceiver(["gov-key"], const, reg)
    d = Directive("control12", "pin-genome", {"action": "ratify"}, time.time() + 3600, "gov-key", "mesh-unknown")
    result = receiver.receive(d)
    assert result is None
    assert receiver.rejected[-1][0] == "unknown_genome_tag"
    return "pass"

def test_no_tag_still_ratifies():
    const = Constitution()
    receiver = DirectiveReceiver(["gov-key"], const)
    d = Directive("control12", "policy", {"rate_limit": 100}, time.time() + 3600, "gov-key")
    result = receiver.receive(d)
    assert result is not None
    assert len(const.ratified_tags) == 0
    return "pass"

def test_tampered_payload_with_tag_rejected():
    reg = GenomeRegistry()
    reg.register("mesh-7de542291", "root-abc-123")
    const = Constitution()
    receiver = DirectiveReceiver(["gov-key"], const, reg)
    d = Directive("control12", "pin-genome", {"action": "ratify"}, time.time() + 3600, "gov-key", "mesh-7de542291")
    d.payload["action"] = "escalate"
    result = receiver.receive(d)
    assert result is None
    assert receiver.rejected[-1][0] == "payload_tamper"
    return "pass"

results = [test_tag_pinned_directive_ratifies(), test_unknown_tag_rejected(), test_no_tag_still_ratifies(), test_tampered_payload_with_tag_rejected()]
print(results)
