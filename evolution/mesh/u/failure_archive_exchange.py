import hashlib, json

class ScarEntry:
    def __init__(self, scar_id, root_cause_hash, source_mesh, severity):
        self.scar_id = scar_id
        self.root_cause_hash = root_cause_hash
        self.source_mesh = source_mesh
        self.severity = severity

class FailureArchiveExchange:
    def __init__(self):
        self.entries = []
        self._seen = set()
    def ingest(self, entry):
        key = entry.root_cause_hash
        if key in self._seen:
            for e in self.entries:
                if e.root_cause_hash == key:
                    e.severity = max(e.severity, entry.severity)
                    break
            return "merged"
        self._seen.add(key)
        self.entries.append(entry)
        return "added"
    def query(self, surface_hash):
        return [e for e in self.entries if e.root_cause_hash == surface_hash]
    def seal(self):
        payload = json.dumps([{"id": e.scar_id, "rch": e.root_cause_hash, "src": e.source_mesh, "sev": e.severity} for e in self.entries], sort_keys=True)
        return hashlib.sha256(payload.encode()).hexdigest()

class ArchiveVerifier:
    @staticmethod
    def verify(archive, expected_seal):
        return archive.seal() == expected_seal
