# Generation 18 — Durable Receipts and Sandbox Boundary Contract

Generation 18 makes execution receipt acceptance restart-safe and introduces a fail-closed preflight contract for a future OS-level sandbox integration.

## Included

- SQLite receipt ledger with WAL mode, FULL synchronous writes, and transactional append.
- Durable uniqueness on \`(worker_id, nonce)\`; a receipt accepted before process shutdown cannot be accepted again after restart.
- Append-only database triggers and an ordered SHA-256 event hash chain.
- Tenant-scoped receipt history queries and chain-integrity verification.
- Durable verification of Generation 17 Ed25519 receipts, including worker trust, task/tenant/input/policy binding, signed workload metadata, and time-window checks.
- An OCI-style isolation profile requiring immutable image and seccomp digests, network isolation, read-only root filesystem, non-root execution, no-new-privileges, bounded memory/CPU/PIDs, and a wall-time ceiling.
- A preflight-only adapter contract. It fails closed if no independently reviewed backend probe is configured or if any required assertion is absent.

## Validation

Run from the repository root:

\`\`\`bash
PYTHONPATH=evolution/mesh python -B evolution/mesh/receipt_ledger_test.py
\`\`\`

The test suite covers restart persistence, tenant scoping, duplicate and concurrent receipt replay, append-only guards, chain tampering, signature/scope rejection, and sandbox fail-closed behavior.

## Security boundary and deployment requirements

The ledger is a local SQLite single-writer reference store, not a distributed consensus database or managed production database. SQLite locking serializes concurrent writers to this database file; a horizontally distributed deployment needs a managed transactional store with equivalent uniqueness and transaction guarantees. The hash chain detects row mutation and reordering within the retained database, but does not independently prevent privileged truncation or prove an externally anchored history. Periodic external anchoring, backups, filesystem permissions, encryption at rest, and operational monitoring remain deployment requirements.

The sandbox adapter is a preflight contract only. This generation does not launch OCI containers, call a container daemon, mount filesystems, create namespaces, apply cgroups, run an artifact, or execute arbitrary code. A positive preflight result is only as trustworthy as the separately reviewed backend probe that reports effective settings. Before execution is enabled, a dedicated adapter must inspect the actual runtime configuration and enforce the profile using OS/container controls; it must be independently tested against escape, network, privilege, resource-exhaustion, and timeout cases. Missing or failing adapters must remain unavailable, never fall back to host execution.

No production database, container runtime, persistent worker, cloud service, network listener, or remote execution capability is provisioned by this generation.
