# Evolution Mesh Generation 6: durable federation transport

Generation 6 adds a durable heartbeat event ledger and a TLS-only federation
receiver adapter. It is a deployable reference component, not a live service.

## Components
- `durable_federation.py`: SQLite WAL ledger, full-sync commits, durable per-node
  sequence/nonce uniqueness, payload digest verification, signed-heartbeat receiver,
  and an HTTPS/TLS server factory.
- `durable_federation_test.py`: persistence across store restart, replay and
  out-of-order rejection, signature validation, disabled-node rejection, and ledger
  integrity checks.

## Transport and deployment
- The server factory requires operator-provided certificate and private-key files,
  enforces TLS 1.2 or later, accepts only POST `/v1/heartbeat`, and caps request
  bodies at 16 KiB.
- The factory returns a server object but never starts it. There is no listener
  startup in CI and no public port is opened by this generation.
- The adapter uses the enrolled node's HMAC key for message authentication. A
  production deployment must migrate to asymmetric node signing keys, mutual TLS,
  managed key storage and rotation, durable backups, database access controls,
  monitoring, and a reviewed network ingress policy.
- SQLite is suitable for a single receiver instance or a local edge node. A
  multi-receiver production deployment needs a transactional shared database and
  tested consistency/partition behavior; do not copy local SQLite files between
  active writers.
- No production credentials, live node addresses, cloud resources, or production
  writes are provisioned or enabled.

## Validation
The existing mesh workflow discovers `*_test.py` and runs this suite automatically.
