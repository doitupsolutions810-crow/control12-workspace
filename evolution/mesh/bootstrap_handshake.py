import hashlib
import hmac
import json
import time


def _canonical_endorsement(root, nonce, responder):
    return json.dumps(
        {"root": root, "nonce": nonce, "responder": responder},
        sort_keys=True,
        separators=(",", ":"),
    )


def _signature(payload, governance_key):
    return hmac.new(
        governance_key.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


class BootstrapNode:
    def __init__(self, node_id, public_key):
        self.node_id = node_id
        self.public_key = public_key
        entropy = f"{node_id}:{time.time_ns()}".encode()
        self.nonce = hashlib.sha256(entropy).hexdigest()

    def request(self):
        return {
            "node_id": self.node_id,
            "public_key": self.public_key,
            "nonce": self.nonce,
        }


class BootstrapResponder:
    def __init__(self, peer_id, governance_key, consensus_root):
        self.peer_id = peer_id
        self.governance_key = governance_key
        self.consensus_root = consensus_root

    def endorse(self, request):
        payload = _canonical_endorsement(
            self.consensus_root, request["nonce"], self.peer_id
        )
        return {
            "root": self.consensus_root,
            "nonce": request["nonce"],
            "responder": self.peer_id,
            "signature": _signature(payload, self.governance_key),
        }


class BootstrapVerifier:
    def __init__(self, seen_nonces=None):
        self.seen_nonces = seen_nonces if seen_nonces is not None else set()

    def verify(self, request, endorsement, expected_root, governance_key):
        try:
            nonce = request["nonce"]
            root = endorsement["root"]
            endorsed_nonce = endorsement["nonce"]
            responder = endorsement["responder"]
            supplied_signature = endorsement["signature"]
        except (KeyError, TypeError):
            return False, "malformed-handshake"

        if nonce in self.seen_nonces:
            return False, "replayed-nonce"
        if endorsed_nonce != nonce:
            return False, "nonce-mismatch"

        payload = _canonical_endorsement(root, endorsed_nonce, responder)
        expected_signature = _signature(payload, governance_key)
        if not isinstance(supplied_signature, str) or not hmac.compare_digest(
            supplied_signature, expected_signature
        ):
            return False, "bad-signature"

        if root != expected_root:
            return False, "tampered-root"

        self.seen_nonces.add(nonce)
        return True, "sealed"
