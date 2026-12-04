# Evolution Mesh Generation 7: asymmetric trust and key lifecycle

Generation 7 adds an Ed25519 identity path alongside the Generation 6 HMAC
reference path. Node private keys remain at the node; the control plane stores
only public-key PEM and a SHA-256 fingerprint used as the key identifier.

## Security features
- Operator-approved enrollment of Ed25519 public keys.
- Ed25519-signed canonical heartbeat envelopes.
- Key rotation requires explicit operator approval and immediately revokes the
  previous key identifier. Old-key heartbeats are rejected.
- Node disablement blocks all further heartbeat ingestion.
- Mutual-TLS context factory requires server certificate, private key, and a
  trusted client CA; client certificates are mandatory and TLS 1.2+ is enforced.
- Multi-node tests verify independent identities, signature tampering, rotation,
  revocation, disabled nodes, and cross-node impersonation rejection.

## Deployment boundary
The mutual-TLS helper constructs and validates a security context only; it does
not bind a socket, start a listener, or configure a public endpoint. No node
private keys are generated for production, persisted, or uploaded to GitHub.
Test keys are ephemeral. Production requires a hardware-backed or managed
private-key store, authenticated enrollment ceremony, CA lifecycle, certificate
rotation, durable registry/revocation state, audit logging, and independent
security review. Existing Generation 6 HMAC transport remains for compatibility
and is not silently upgraded.

## Validation
The workflow installs the pinned-minimum cryptography dependency and runs the
mesh test suite on ephemeral GitHub-hosted runners only.
