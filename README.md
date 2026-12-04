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
export ALLOW_AGENT_EXECUTION=true
export CONTROL12_FORGE_URL=http://localhost:3001
cd app
uvicorn main:app --host 0.0.0.0 --port 8080
```

Open http://localhost:8080

## Evolution Mesh generations

- [Generation 4 autonomy boundaries](evolution/mesh/AUTONOMY.md)
- [Generation 5 node identity and liveness](evolution/mesh/GENERATION-5.md)
- [Generation 6 durable federation adapter](evolution/mesh/GENERATION-6.md)
- [Generation 7 asymmetric federation trust](evolution/mesh/GENERATION-7.md)
- [Generation 8 durable governance and audit](evolution/mesh/GENERATION-8.md)

Generation 8 adds an opt-in SQLite-backed public-key registry, explicit operator-attributed enrollment and rotation, key revocation and disablement, a hash-chained audit trail with optional Ed25519 signatures, and a deterministic three-node staging rehearsal. The registry is a local single-writer reference adapter, not a distributed production database.

## Checkpoint continuity and staging

Every main-branch mesh release exports a path-bound Merkle manifest and GitHub artifact attestation. The checkpoint importer requires the exact source commit, verified provenance, and manifest-to-source hash agreement. A separate ephemeral GitHub-hosted staging job independently verifies the published checkpoint and rehearses recovery.

Autonomy is limited to ephemeral CI and disposable fixtures. Production-node access, production filesystem or topology changes, secret management, PR merges, and application deployment remain disabled. The worker does not provision a persistent host or establish a live multi-node mesh.

See [Evolution Mesh autonomy controls](evolution/mesh/AUTONOMY.md).

## Security boundaries

- Production fabric apply remains disabled by default.
- Host-ONLY execution has no implicit network access.
- Training and model promotion remain behind human confirmation.
- The SQLite reference registry is single-writer and local; production needs a reviewed HA database, independently managed signing keys, externally anchored audit checkpoints, and security review.

## Generation 8: durable governance and audit

Generation 8 adds an opt-in SQLite-backed public-key registry, explicit operator-attributed enrollment and rotation, key revocation and disablement, a hash-chained audit trail with optional Ed25519 signatures, and a deterministic three-node staging rehearsal. The registry is a local single-writer reference adapter, not a distributed production database. See [Generation 8 documentation](evolution/mesh/GENERATION-8.md).
