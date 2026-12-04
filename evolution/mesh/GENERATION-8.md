# Generation 8 — Durable governance and audit

Generation 8 adds three cooperating capabilities:

1. **Durable node governance** — SQLite-backed enrollment, key rotation, disablement, and revocation. Only public keys are persisted. Enrollment and rotation require an explicit operator-approval flag and an attributable actor.
2. **Tamper-evident audit history** — every governance mutation appends an ordered SHA-256 hash-chained event. When an Ed25519 audit signer is configured, each event hash is also signed. Verification checks chain continuity, event content, and available signatures.
3. **Deterministic multi-node rehearsal** — the staging test enrolls three ephemeral nodes, accepts signed heartbeats, restarts the registry and ledger, rotates and revokes a key, disables a node, and detects audit tampering.

## Interface

`DurableNodeRegistry(database, audit_signer=None)` implements the Generation 7 receiver's `get()` and `key_revoked()` interface. Its mutating methods are `enroll()`, `rotate()`, and `disable()`. Each mutation requires an actor; enrollment and rotation additionally require `approved=True`.

`audit_events()` returns ordered audit records. `verify_audit()` reports validity and the event that failed verification.

## Storage and trust boundary

- SQLite WAL and FULL synchronous mode are used for a local, single-writer reference implementation.
- This is not a distributed consensus store, multi-region database, or production high-availability registry.
- The registry stores public keys only. Node private keys and audit signing keys must remain outside the repository and database.
- The audit log is tamper-evident, not immutable against an attacker who can rewrite the database and recompute all hashes. Production requires externally anchored checkpoints or write-once audit storage.
- Audit signatures are verified against the public key embedded in each event. Production must pin and govern trusted audit signer keys independently.
- No listener, production node, network endpoint, cloud resource, or repair action is provisioned or activated.
- The Generation 7 in-memory registry remains supported; this implementation is an opt-in adapter.

## Run

```bash
PYTHONPATH=evolution/mesh python -B evolution/mesh/durable_governance_test.py
```
