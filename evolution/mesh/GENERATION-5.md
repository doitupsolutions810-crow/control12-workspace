# Evolution Mesh Generation 5: node identity and liveness

Generation 5 adds a testable control-plane reference layer for explicitly enrolled
nodes, authenticated heartbeat messages, monotonic sequence/replay checks, stale
node detection, and threshold-based steward approval of recovery intent.

## Components

- `node_identity.py`: operator-approved node allowlist, signed heartbeat envelopes,
  signature and clock-window validation, monotonic sequence enforcement, nonce
  replay protection, alive/offline/disabled status, and a distinct-steward approval
  gate bound to a specific recovery plan.
- `node_identity_test.py`: adversarial and positive tests for identity enrollment,
  heartbeat validation, replay/tampering/staleness, and approval threshold behavior.

## Security and autonomy boundary

- Enrollment requires explicit operator approval and injected per-node keys.
- Heartbeats are authenticated and cannot be replayed within the monitor's process.
- A node is marked offline after the configured freshness window; offline status
  never grants repair permission.
- Recovery authorization requires distinct steward signatures over the exact plan
  identity, target node, checkpoint, and expiry.
- The approval gate authorizes intent only. It does not execute recovery or access
  a node, filesystem, database, cluster, or production service.
- The reference implementation uses HMAC-SHA256 for dependency-free testability.
  Production federation should use asymmetric per-node signatures, durable replay
  state, protected key storage, authenticated transport, rotation/revocation,
  clock synchronization, and an independently reviewed quorum policy.
- No persistent node host or live federation transport is provisioned by this
  generation. GitHub Actions remains the only enabled execution environment.

## Validation

The repository's existing mesh workflow discovers `*-test.py` and `*_test.py`
automatically, so this test suite joins the existing push, schedule, and manual
checkpoint validation.
