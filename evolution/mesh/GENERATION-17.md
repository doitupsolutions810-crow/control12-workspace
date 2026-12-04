# Generation 17 — Isolated Worker Runtime

Generation 17 introduces a policy-gated reference worker runtime and signed execution receipts.

## Included

- Explicit workload allowlist: deterministic \`sha256\` and \`json-validate\` handlers only.
- Tenant allowlist, strict byte-only artifacts, SHA-256 input binding, and bounded input/output sizes.
- A policy digest binds each receipt to the exact local policy limits and allowlists.
- Ed25519-signed receipts bind worker, task, tenant, workload, input/output digests, policy digest, timestamp, nonce, status, and observed runtime.
- Receipt verification checks trusted worker keys, expected task/tenant/input/policy, timestamp window, signature, and in-process nonce replay.
- Tests cover tampering, replay, wrong tenant, unsupported workloads, malformed JSON, size violations, and digest mismatch.

## Security boundary

This is an isolated *contract/reference executor*, not an OS-level sandbox. It does not launch Docker, containers, subprocesses, shell commands, scripts, interpreters, network requests, dynamic imports, or filesystem paths. Artifacts are supplied as bounded in-memory bytes; no artifact is fetched or persisted. The queue and authenticated gateway remain separate integration layers.

The receipt verifier's replay set is in-memory and process-local. Production deployment requires durable transactional nonce storage, an externally managed worker trust registry, real OS/container isolation, cgroups or equivalent CPU/memory limits, process-level wall-clock enforcement, secure artifact storage, TLS, rate limiting, and operational monitoring. The reported runtime is measured around a built-in handler; it is not a hard preemption mechanism.

## Run

\`\`\`bash
PYTHONPATH=evolution/mesh python -B evolution/mesh/isolated_runtime_test.py
\`\`\`

No production runtime, listener, persistent worker, cloud service, or remote execution is provisioned by this generation.
