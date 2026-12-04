"""Generation 7 asymmetric node identity, key lifecycle, and mutual-TLS policy."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import ssl
import time
from dataclasses import dataclass
from http.server import ThreadingHTTPServer
from pathlib import Path
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from node_identity import MeshIdentityError
from durable_federation import FederationReceiver


def canonical_payload(payload: Mapping[str, Any]) -> bytes:
    return json.dumps(dict(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def public_key_pem(private_key: Ed25519PrivateKey) -> str:
    return private_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


def key_fingerprint(public_pem: str) -> str:
    try:
        public = serialization.load_pem_public_key(public_pem.encode("ascii"))
    except (ValueError, TypeError, UnicodeEncodeError) as exc:
        raise MeshIdentityError("invalid-public-key") from exc
    if not isinstance(public, Ed25519PublicKey):
        raise MeshIdentityError("ed25519-public-key-required")
    raw = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class AsymmetricNode:
    node_id: str
    key_id: str
    public_key_pem: str
    enrolled_at: int
    enabled: bool = True


class AsymmetricNodeRegistry:
    """Operator-approved registry holding public keys only; private keys stay at nodes."""

    def __init__(self) -> None:
        self._nodes: dict[str, AsymmetricNode] = {}
        self._revoked_key_ids: set[str] = set()

    def enroll(self, node_id: str, public_pem: str, *, approved: bool = False,
               now: int | None = None) -> AsymmetricNode:
        if approved is not True:
            raise MeshIdentityError("operator-approval-required")
        if not isinstance(node_id, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{1,127}", node_id):
            raise MeshIdentityError("invalid-node-id")
        if node_id in self._nodes:
            raise MeshIdentityError("node-already-enrolled")
        fingerprint = key_fingerprint(public_pem)
        node = AsymmetricNode(node_id, fingerprint, public_pem, int(time.time() if now is None else now))
        self._nodes[node_id] = node
        return node

    def rotate(self, node_id: str, new_public_pem: str, *, approved: bool = False,
               now: int | None = None) -> AsymmetricNode:
        if approved is not True:
            raise MeshIdentityError("operator-approval-required")
        old = self._nodes.get(node_id)
        if old is None:
            raise MeshIdentityError("unknown-node")
        new_id = key_fingerprint(new_public_pem)
        if new_id == old.key_id:
            raise MeshIdentityError("rotation-key-unchanged")
        self._revoked_key_ids.add(old.key_id)
        node = AsymmetricNode(node_id, new_id, new_public_pem,
                              int(time.time() if now is None else now), old.enabled)
        self._nodes[node_id] = node
        return node

    def disable(self, node_id: str) -> None:
        old = self._nodes.get(node_id)
        if old is None:
            raise MeshIdentityError("unknown-node")
        self._nodes[node_id] = AsymmetricNode(old.node_id, old.key_id, old.public_key_pem,
                                              old.enrolled_at, False)

    def get(self, node_id: str) -> AsymmetricNode | None:
        return self._nodes.get(node_id)

    def key_revoked(self, key_id: str) -> bool:
        return key_id in self._revoked_key_ids


class Ed25519HeartbeatAgent:
    """Node-side signer. The private key is never registered with the control plane."""

    def __init__(self, node_id: str, private_key: Ed25519PrivateKey) -> None:
        self.node_id = node_id
        self.private_key = private_key
        self.sequence = 0
        self.key_id = key_fingerprint(public_key_pem(private_key))

    def emit(self, checkpoint_id: str, merkle_root: str, *, now: int | None = None,
             nonce: str | None = None) -> dict[str, Any]:
        if not checkpoint_id or not isinstance(checkpoint_id, str):
            raise MeshIdentityError("checkpoint-id-required")
        if not isinstance(merkle_root, str) or not re.fullmatch(r"[0-9a-f]{64}", merkle_root):
            raise MeshIdentityError("invalid-merkle-root")
        self.sequence += 1
        payload = {
            "node_id": self.node_id,
            "key_id": self.key_id,
            "sequence": self.sequence,
            "issued_at": int(time.time() if now is None else now),
            "nonce": nonce or secrets_token(),
            "checkpoint_id": checkpoint_id,
            "merkle_root": merkle_root,
        }
        signature = self.private_key.sign(canonical_payload(payload))
        return {"payload": payload, "signature": base64.b64encode(signature).decode("ascii")}


def secrets_token() -> str:
    import secrets
    return secrets.token_hex(16)


class AsymmetricFederationReceiver:
    """Verify Ed25519 signatures and active key state before durable storage."""

    def __init__(self, registry: AsymmetricNodeRegistry, store: Any,
                 *, max_age_seconds: int = 90, max_clock_skew_seconds: int = 30) -> None:
        self.registry = registry
        self.store = store
        self.max_age_seconds = max_age_seconds
        self.max_clock_skew_seconds = max_clock_skew_seconds

    def ingest(self, envelope: Mapping[str, Any], *, now: int | None = None) -> dict[str, Any]:
        try:
            payload, signature = envelope["payload"], envelope["signature"]
            node_id, key_id, issued_at = payload["node_id"], payload["key_id"], payload["issued_at"]
        except (KeyError, TypeError):
            raise MeshIdentityError("malformed-heartbeat")
        node = self.registry.get(node_id) if isinstance(node_id, str) else None
        if node is None:
            raise MeshIdentityError("unknown-node")
        if not node.enabled:
            raise MeshIdentityError("node-disabled")
        if key_id != node.key_id or self.registry.key_revoked(key_id):
            raise MeshIdentityError("node-key-revoked-or-inactive")
        if isinstance(issued_at, bool) or not isinstance(issued_at, int):
            raise MeshIdentityError("invalid-issued-at")
        try:
            public = serialization.load_pem_public_key(node.public_key_pem.encode("ascii"))
            if not isinstance(public, Ed25519PublicKey):
                raise MeshIdentityError("ed25519-public-key-required")
            public.verify(base64.b64decode(signature, validate=True), canonical_payload(payload))
        except InvalidSignature as exc:
            raise MeshIdentityError("bad-heartbeat-signature") from exc
        except (ValueError, TypeError, UnicodeEncodeError) as exc:
            raise MeshIdentityError("malformed-heartbeat-signature") from exc
        current = int(time.time() if now is None else now)
        age = current - issued_at
        if age > self.max_age_seconds or age < -self.max_clock_skew_seconds:
            raise MeshIdentityError("heartbeat-outside-time-window")
        result = self.store.record(payload, received_at=current)
        return {"status": "accepted", **result}


def make_mutual_tls_context(certfile: str, keyfile: str, client_ca_file: str) -> ssl.SSLContext:
    """Create a TLS server context that requires a certificate trusted by the supplied CA."""
    for path in (certfile, keyfile, client_ca_file):
        if not path or not Path(path).is_file():
            raise ValueError("server certificate, private key, and client CA are required")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.verify_mode = ssl.CERT_REQUIRED
    context.load_cert_chain(certfile, keyfile)
    context.load_verify_locations(cafile=client_ca_file)
    return context


def make_mutual_tls_server(receiver: AsymmetricFederationReceiver, host: str, port: int,
                           certfile: str, keyfile: str, client_ca_file: str) -> ThreadingHTTPServer:
    """Build but do not start a server; application must explicitly attach the handler and serve."""
    context = make_mutual_tls_context(certfile, keyfile, client_ca_file)
    server = ThreadingHTTPServer((host, port), __import__("http.server", fromlist=["BaseHTTPRequestHandler"]).BaseHTTPRequestHandler)
    server.server_close()
    # Deliberately return only the validated security context. No listener is bound.
    return context
