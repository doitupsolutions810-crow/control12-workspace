"""Deterministic export and verification for the CONTROL12 Evolution Mesh."""
import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
from datetime import datetime, timezone


class ExportScript:
    """Build a deterministic, path-bound Merkle manifest for mesh Python sources."""

    LEAF_DOMAIN = b"control12-mesh-leaf-v1\0"
    NODE_DOMAIN = b"control12-mesh-node-v1\0"
    EMPTY_DOMAIN = b"control12-mesh-empty-v1"

    def __init__(self, root_dir, governance_key="", preamble_hash=""):
        self.root_dir = Path(root_dir)
        self.governance_key = governance_key or ""
        self.preamble_hash = preamble_hash
        self.manifest = []

    @staticmethod
    def _sha256(content):
        if isinstance(content, str):
            content = content.encode("utf-8")
        return hashlib.sha256(content).hexdigest()

    def _check_clean_tree(self):
        if not self.root_dir.is_dir():
            raise FileNotFoundError(f"mesh root does not exist: {self.root_dir}")
        for dirpath, dirnames, filenames in os.walk(self.root_dir, topdown=True, followlinks=False):
            if "__pycache__" in dirnames:
                return False
            for name in dirnames:
                path = Path(dirpath) / name
                if path.is_symlink():
                    raise ValueError(f"symlinked directory is not exportable: {path}")
            for name in filenames:
                path = Path(dirpath) / name
                if path.suffix == ".pyc":
                    return False
                if path.is_symlink():
                    raise ValueError(f"symlinked file is not exportable: {path}")
        return True

    def build_manifest(self):
        if not self._check_clean_tree():
            raise ValueError("dirty tree: __pycache__ or .pyc detected")

        manifest = []
        for dirpath, dirnames, filenames in os.walk(self.root_dir, topdown=True, followlinks=False):
            dirnames.sort()
            for filename in sorted(filenames):
                if not filename.endswith(".py"):
                    continue
                full_path = Path(dirpath) / filename
                data = full_path.read_bytes()
                relative_path = full_path.relative_to(self.root_dir).as_posix()
                manifest.append({
                    "path": relative_path,
                    "hash": hashlib.sha256(data).hexdigest(),
                    "size": len(data),
                })

        manifest.sort(key=lambda entry: entry["path"])
        if not manifest:
            raise ValueError("empty mesh: no Python source files found")
        self.manifest = manifest
        return manifest

    @classmethod
    def merkle_root(cls, manifest):
        if not manifest:
            return hashlib.sha256(cls.EMPTY_DOMAIN).hexdigest()

        level = []
        for entry in manifest:
            path = entry["path"].encode("utf-8")
            content_digest = bytes.fromhex(entry["hash"])
            level.append(hashlib.sha256(cls.LEAF_DOMAIN + path + b"\0" + content_digest).digest())

        while len(level) > 1:
            if len(level) % 2:
                level.append(level[-1])
            level = [
                hashlib.sha256(cls.NODE_DOMAIN + level[index] + level[index + 1]).digest()
                for index in range(0, len(level), 2)
            ]
        return level[0].hex()

    def compute_root_hash(self):
        if not self.manifest:
            self.build_manifest()
        return self.merkle_root(self.manifest)

    def sign_token(self, root_hash, commit=None):
        issued_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        payload = json.dumps({
            "schema": "control12.mesh-bootstrap/v1",
            "preamble": self.preamble_hash,
            "merkle_root": root_hash,
            "commit": commit or os.environ.get("GITHUB_SHA") or None,
            "issued_at": issued_at,
        }, sort_keys=True, separators=(",", ":"))
        token_id = self._sha256(payload)
        if self.governance_key:
            signature = hmac.new(
                self.governance_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
            ).hexdigest()
            algorithm = "HMAC-SHA256"
            verification = "hmac"
        else:
            signature = None
            algorithm = "SHA256-DIGEST"
            verification = "digest-only"
        return {
            "payload": payload,
            "token_id": token_id,
            "algorithm": algorithm,
            "signature": signature,
            "verification": verification,
        }

    def verify_token(self, token):
        payload = token.get("payload", "")
        expected_id = self._sha256(payload)
        if not hmac.compare_digest(expected_id, token.get("token_id", "")):
            return False
        signature = token.get("signature")
        if signature is None:
            return token.get("algorithm") == "SHA256-DIGEST"
        if not self.governance_key or token.get("algorithm") != "HMAC-SHA256":
            return False
        expected = hmac.new(
            self.governance_key.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def export(self, commit=None):
        self.build_manifest()
        root_hash = self.compute_root_hash()
        token = self.sign_token(root_hash, commit=commit)
        return {
            "schema": "control12.mesh-export/v1",
            "commit": commit or os.environ.get("GITHUB_SHA") or None,
            "file_count": len(self.manifest),
            "manifest": self.manifest,
            "merkle_root": root_hash,
            "root_hash": root_hash,
            "bootstrap_token": token,
        }


class ExportVerifier:
    def __init__(self, governance_key=None):
        self.governance_key = governance_key or ""

    def verify(self, export_data, file_contents):
        manifest = export_data.get("manifest", [])
        paths = [entry.get("path") for entry in manifest]
        if paths != sorted(paths) or len(paths) != len(set(paths)):
            return False, "manifest paths are not uniquely sorted"

        normalized_manifest = []
        for entry in manifest:
            path = entry.get("path")
            content = file_contents.get(path)
            if content is None:
                return False, "missing file"
            content_bytes = content.encode("utf-8") if isinstance(content, str) else content
            digest = hashlib.sha256(content_bytes).hexdigest()
            if not hmac.compare_digest(digest, entry.get("hash", "")):
                return False, f"hash mismatch: {path}"
            if len(content_bytes) != entry.get("size"):
                return False, f"size mismatch: {path}"
            normalized_manifest.append({
                "path": path,
                "hash": digest,
                "size": len(content_bytes),
            })

        root = ExportScript.merkle_root(normalized_manifest)
        expected_root = export_data.get("merkle_root") or export_data.get("root_hash")
        if not expected_root or not hmac.compare_digest(root, expected_root):
            return False, "Merkle root mismatch"
        if export_data.get("root_hash") not in (None, root):
            return False, "legacy root hash mismatch"

        token = export_data.get("bootstrap_token", {})
        try:
            token_payload = json.loads(token.get("payload", "{}"))
        except (TypeError, json.JSONDecodeError):
            return False, "invalid bootstrap token payload"
        if token_payload.get("merkle_root") != root:
            return False, "bootstrap token root mismatch"

        exporter = ExportScript(".", self.governance_key)
        if not exporter.verify_token(token):
            return False, "invalid bootstrap token"
        if token.get("signature") is None:
            return True, "verified (digest-only; authenticity requires GitHub attestation)"
        return True, "verified"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parent),
                        help="mesh source directory (default: this file's directory)")
    parser.add_argument("--output", required=True, help="path for the JSON export")
    parser.add_argument("--commit", default=os.environ.get("GITHUB_SHA"),
                        help="source commit SHA (defaults to GITHUB_SHA)")
    parser.add_argument("--preamble-path", default=None,
                        help="preamble source file (defaults to ROOT/preamble.py)")
    args = parser.parse_args(argv)

    root = Path(args.root)
    preamble_path = Path(args.preamble_path) if args.preamble_path else root / "preamble.py"
    if not preamble_path.is_file():
        parser.error(f"preamble file not found: {preamble_path}")
    preamble_hash = hashlib.sha256(preamble_path.read_bytes()).hexdigest()

    exporter = ExportScript(
        root_dir=root,
        governance_key=os.environ.get("CONTROL12_GOVERNANCE_KEY", ""),
        preamble_hash=preamble_hash,
    )
    data = exporter.export(commit=args.commit)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(output)

    print(f"MERKLE_ROOT={data['merkle_root']}")
    print(f"BOOTSTRAP_TOKEN_ID={data['bootstrap_token']['token_id']}")
    print(f"BOOTSTRAP_TOKEN_VERIFICATION={data['bootstrap_token']['verification']}")


if __name__ == "__main__":
    main()
