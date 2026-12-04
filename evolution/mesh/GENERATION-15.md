# Generation 15 — Durable authenticated worker service

Generation 15 connects the Generation 9 planner to a persistent queue boundary without granting workers host execution privileges.

## Included
- SQLite WAL/FULL durable task queue with tenant IDs, capability requirements, idempotency keys, task state and result digests.
- Operator-approved Ed25519 worker enrollment; only public keys are stored.
- Signed claim, heartbeat and completion requests with timestamp windows and persistent nonce replay prevention.
- Atomic task leases, expiry/requeue, lease ownership checks and worker disablement that returns leased tasks to the queue.
- Tenant and capability matching before assignment.
- Task payloads remain outside this service: workers receive metadata and a SHA-256 content digest only.

## Validate
\`PYTHONPATH=evolution/mesh python -B evolution/mesh/durable_worker_service_test.py\`

## Security and deployment boundary
This is a local, single-writer SQLite reference service. It exposes Python methods, not an HTTP listener. Put a future API adapter behind TLS, network policy, rate limiting and service authentication; use a managed transactional database for multi-instance operation. Worker private keys remain on workers and are never stored here. A task completion is a signed digest receipt, not proof that a task was safely executed. This service does not launch processes, fetch payloads, invoke remote workers, mount host filesystems, deploy infrastructure or perform repairs. Worker runtime isolation and policy enforcement remain separate required controls.
