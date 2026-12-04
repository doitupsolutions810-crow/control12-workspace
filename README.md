# CONTROL12 Workspace

**User-facing ChatBot + Agent Orchestration Coding Workspace**

Backed by Trinity Core (AttestPipe cryptographic spine, Autonomous Cycle Kernel, Host-ONLY execution, Operational Bridge) and CONTROL12 FORGE.

## Features

- **Agent ChatBot** — every gated turn can be attested and run through the Cycle Kernel
- **Coding Workspace** — in-browser file read/write for agent-orchestrated coding
- **Forge Tool Spec** — submit portable tool definitions through AttestPipe → Host-ONLY → FORGE path
- **Live Status** — gate, receipts, bridge, forge URL
- **Explicit gates** — `ALLOW_AGENT_EXECUTION=true` required for forge / cycle / pipeline actions

## Quick start

```bash
cd control12-workspace
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Optional: enable privileged agent actions
export CONTROL12_BASIC_AUTH_USER=workspace-operator
export CONTROL12_BASIC_AUTH_PASSWORD='<set-a-strong-secret>'
export ALLOW_AGENT_EXECUTION=true
export CONTROL12_FORGE_URL=http://localhost:3001

# Run (from app/ or with PYTHONPATH)
cd app
uvicorn main:app --host 0.0.0.0 --port 8080
```

Open http://localhost:8080

## Authentication boundary

All routes except GET /api/health require HTTP Basic authentication configured with both CONTROL12_BASIC_AUTH_USER and CONTROL12_BASIC_AUTH_PASSWORD. If either value is absent, protected routes return HTTP 503 rather than silently running unauthenticated. Incorrect or missing credentials return HTTP 401.

Use this only behind HTTPS or a trusted private ingress; Basic credentials are not encrypted by the authentication scheme itself. Keep credentials in the deployment secret manager, not in source control. ALLOW_AGENT_EXECUTION=true is an additional capability gate, not a substitute for authentication.

## API

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Workspace UI |
| GET | `/api/health` | Health + gate |
| GET | `/api/status` | Full system status |
| POST | `/api/chat` | ChatBot turn |
| POST | `/api/tools/forge` | Forge tool spec (gated) |
| GET/PUT | `/api/code` | Coding workspace files |
| POST | `/api/agent` | Cycle / pipeline / status actions (gated) |
| GET | `/api/receipts` | Recent attestation receipts |

## Evolution Mesh checkpoint continuity

Every main-branch mesh release exports a path-bound Merkle manifest and GitHub artifact attestation. The release workflow independently verifies that attestation against the repository, the `main` source ref, the source commit, and the designated mesh-release workflow before importing the checkpoint.

The checkpoint importer requires:
- GitHub CLI authentication through `GH_TOKEN`
- A checkout whose `HEAD` exactly matches the manifest commit
- A successful `gh attestation verify` result
- Exact manifest-to-source-file hash and size agreement

To import and rehearse a published checkpoint from a checkout at its exact commit:

```bash
gh auth status
python -B evolution/mesh/checkpoint_import.py \
  --export dist/mesh-export.json \
  --repo doitupsolutions810-crow/control12-workspace \
  --repo-root . \
  --source-ref refs/heads/main
```

The importer runs a controlled staging drill entirely in memory: it creates divergence, detects it, applies a one-use recovery plan, and verifies convergence. It does not write to a live node or alter checkout files. For provenance verification, the importer uses the GitHub CLI's `gh attestation verify` command with repository, signer workflow, source ref, and source commit constraints.

## Generation 4: autonomous staging worker

The checkpoint workflow now runs on pushes to `main`, daily at 03:17 UTC, and by manual dispatch. After publishing a checkpoint, it starts a second independent GitHub-hosted runner. That runner checks out the exact commit, downloads the release manifest, independently verifies its GitHub attestation, imports it, and runs the divergence/recovery/convergence drill. Results are recorded in the worker job summary.

Autonomy is enabled only for ephemeral CI and disposable staging fixtures. Production-node access, production filesystem or topology changes, secret management, pull-request merges, and application deployment remain disabled. The worker is ephemeral; this does not provision a persistent host or establish a live multi-node mesh.

See [Generation 4 autonomy boundaries and operator controls](evolution/mesh/AUTONOMY.md).

## Control12 bounds

- Production fabric apply remains disabled by default
- Host-ONLY: no implicit network from the execution boundary
- Training and model promotion stay behind human confirmation gates
- Cryptographic governance (receipts, epochs) — not promises

Control704 · Avrone Due’Krey · Control12-lattice-op
## Generation 5: node identity and liveness

Generation 5 adds an operator-approved node registry, authenticated heartbeat envelopes, monotonic sequence and replay checks, stale-node detection, and threshold-based steward approval for recovery intent. The approval gate does not execute repairs or access production systems. The dependency-free reference implementation and test suite are documented in [Generation 5](evolution/mesh/GENERATION-5.md). Live node transport, persistent hosts, production credentials, and production writes remain unprovisioned and disabled.
## Generation 6: durable federation adapter

Generation 6 adds a SQLite-backed append-only heartbeat ledger, restart-safe sequence and nonce replay protection, payload integrity checks, and an opt-in TLS 1.2+ federation receiver factory. The server factory does not start a listener; CI does not expose a port or connect production nodes. See [Generation 6 documentation](evolution/mesh/GENERATION-6.md) for transport, storage, and deployment constraints.
## Generation 7: asymmetric federation trust

Generation 7 adds Ed25519 node signatures, operator-approved key enrollment and rotation, immediate old-key revocation, multi-node identity tests, and a mutual-TLS context requiring client certificates. The helper creates a security context only; it does not bind a socket or start a listener. See [Generation 7 documentation](evolution/mesh/GENERATION-7.md).

## Generation 8: durable governance and audit

Generation 8 adds an opt-in SQLite-backed public-key registry, explicit operator-attributed enrollment and rotation, key revocation and disablement, a hash-chained audit trail with optional Ed25519 signatures, and a deterministic three-node staging rehearsal. The registry is a local single-writer reference adapter, not a distributed production database. See [Generation 8 documentation](evolution/mesh/GENERATION-8.md).

## Evolution Mesh Generations 9–14

The integrated reference control plane adds capability-aware scheduling (Gen9), fail-closed sandbox simulation (Gen10), explainable anomaly detection (Gen11), multi-steward recovery approval (Gen12), tenant-scoped app catalog (Gen13), and signed capability-scoped federation (Gen14). See [Generations 9–14](evolution/mesh/GENERATIONS-9-14.md), [implementation](evolution/mesh/evolution_platform.py), and its regression tests. These are local reference implementations: no live remote dispatch, host execution, automatic repair, public marketplace, or production federation is enabled.

## Generation 15: durable authenticated worker service

Generation 15 adds a SQLite-backed tenant-scoped task queue, operator-approved Ed25519 worker enrollment, signed claim/heartbeat/completion requests, timestamp and nonce replay protection, atomic leases, expiry/requeue, idempotent submission, and signed result-digest receipts. The service transports task metadata and content digests only; it does not fetch payloads, execute commands, or start a network listener. See [Generation 15](evolution/mesh/GENERATION-15.md), [worker service](evolution/mesh/worker_service.py), and [tests](evolution/mesh/durable_worker_service_test.py).

## Generation 16: authenticated API boundary

Generation 16 adds a framework-neutral WSGI application factory for tenant-authenticated task submission/status and signed worker claim/heartbeat/completion routes. It applies strict JSON limits and response headers, and does not start a listener or execute task payloads. Production identity verification, TLS, rate limiting and managed storage remain deployment requirements. See [Generation 16](evolution/mesh/GENERATION-16.md), [gateway](evolution/mesh/gateway.py), and [tests](evolution/mesh/gateway_test.py).


## Generation 17: policy-gated isolated worker runtime

Generation 17 adds a bounded in-memory reference executor with a strict built-in workload allowlist, tenant and artifact digest checks, resource ceilings, and Ed25519-signed execution receipts with replay verification. It does not run arbitrary code, shell commands, containers, network requests, or filesystem operations. The receipt replay cache is process-local; OS-level isolation and durable production controls remain deployment requirements. See [Generation 17](evolution/mesh/GENERATION-17.md), [runtime](evolution/mesh/isolated_runtime.py), and [tests](evolution/mesh/isolated_runtime_test.py).
