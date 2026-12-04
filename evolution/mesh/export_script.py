import hashlib, json, os, time

class ExportScript:
    def __init__(self, root_dir, governance_key, preamble_hash):
        self.root_dir = root_dir
        self.governance_key = governance_key
        self.preamble_hash = preamble_hash
        self.manifest = []

    def _sha256(self, content):
        return hashlib.sha256(content.encode()).hexdigest()

    def _check_clean_tree(self):
        # Reject if any .pyc or __pycache__ present
        for dirpath, dirnames, filenames in os.walk(self.root_dir):
            if '__pycache__' in dirnames:
                return False
        return True

    def build_manifest(self):
        if not self._check_clean_tree():
            raise ValueError("dirty tree: __pycache__ detected")
        manifest = []
        for dirpath, _, filenames in os.walk(self.root_dir):
            for f in sorted(filenames):
                if f.endswith('.py'):
                    full = os.path.join(dirpath, f)
                    rel = os.path.relpath(full, self.root_dir)
                    with open(full) as fh:
                        content = fh.read()
                    h = self._sha256(content)
                    manifest.append({"path": rel, "hash": h, "size": len(content)})
        self.manifest = manifest
        return manifest

    def compute_root_hash(self):
        if not self.manifest:
            self.build_manifest()
        combined = "".join(m["hash"] for m in self.manifest)
        return self._sha256(combined)

    def sign_token(self, root_hash):
        payload = json.dumps({"preamble": self.preamble_hash, "root": root_hash, "ts": int(time.time())}, sort_keys=True)
        sig = self._sha256(payload + self.governance_key)
        return {"payload": payload, "signature": sig}

    def verify_token(self, token):
        expected = self._sha256(token["payload"] + self.governance_key)
        return expected == token["signature"]

    def export(self):
        root = self.compute_root_hash()
        token = self.sign_token(root)
        return {"manifest": self.manifest, "root_hash": root, "bootstrap_token": token}

class ExportVerifier:
    def __init__(self, governance_key):
        self.governance_key = governance_key

    def verify(self, export_data, file_contents):
        # Recompute hashes from provided contents
        recomputed = []
        for entry in export_data["manifest"]:
            content = file_contents.get(entry["path"])
            if content is None:
                return False, "missing file"
            h = hashlib.sha256(content.encode()).hexdigest()
            if h != entry["hash"]:
                return False, f"hash mismatch: {entry['path']}"
            recomputed.append(h)
        combined = "".join(recomputed)
        root = hashlib.sha256(combined.encode()).hexdigest()
        if root != export_data["root_hash"]:
            return False, "root hash mismatch"
        # Verify token
        token = export_data["bootstrap_token"]
        expected = hashlib.sha256(token["payload"] + self.governance_key).hexdigest()
        if expected != token["signature"]:
            return False, "invalid token signature"
        return True, "verified"
