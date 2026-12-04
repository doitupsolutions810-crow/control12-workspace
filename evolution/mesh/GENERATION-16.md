# Generation 16 — Authenticated API boundary

Generation 16 exposes Generation 15 through a framework-neutral WSGI application factory. The factory returns a callable application and never binds a port, starts a listener, or launches a worker process.

## API surface
- POST /v1/tasks — submit digest-only task metadata under an injected tenant identity.
- GET /v1/tasks/{task_id} — tenant-scoped task status.
- POST /v1/workers/claim — signed worker claim.
- POST /v1/workers/heartbeat — signed lease heartbeat.
- POST /v1/workers/complete — signed result-digest receipt.

## Controls
- Tenant authentication is injected by the deployment's trusted identity provider; absent or invalid identity fails closed.
- Worker routes reuse Generation 15 Ed25519 signatures, timestamps, nonce replay protection and lease ownership.
- JSON content type required; request body capped at 16 KiB; strict task field allowlist.
- Responses include no-store and nosniff headers; errors avoid exposing internal exception details.
- Tenant status queries are scoped by authenticated tenant. Task content and executable payloads are never accepted by the API.

## Validate
PYTHONPATH=evolution/mesh python -B evolution/mesh/gateway_test.py

## Deployment boundary
This is an application adapter, not a deployed API gateway. A production deployment must supply TLS termination, a trusted identity provider, rate limits, network policy, request logging with secret redaction, and a managed transactional database. Do not trust caller-supplied tenant headers without cryptographic validation by the injected authenticator. No container runtime, command execution, filesystem mount, or remote worker launch is provided in this generation.
