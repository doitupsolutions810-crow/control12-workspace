# Generation 21 — Brier allocation actuator wired into worker claim ordering

Generation 21 closes the self-allocation loop between the Brier Allocation Actuator
(Generation 20) and the Generation 15 durable worker queue.

## What changed

- `worker_service.py` accepts an optional `allocation_resolver` and gains
  `allocation_priority` / `allocation_action` columns on tasks, plus an
  `allocation_log` table with hash-chained sealed entries.
- New `set_allocation(task_id, tenant_id, priority, action, actor)` stamps a
  decision onto a queued task and seals it: SHA-256 over canonical JSON of the
  entry, logged with actor and timestamp.
- `claim()` now orders queued tasks by `allocation_priority DESC, created_at,
  task_id` and skips any task at or below the park floor (-100). Lease responses
  include the allocation priority and action so workers can observe why they
  were selected.
- `task_status()` surfaces allocation fields.
- Backward compatible: without any allocation stamps, ordering falls back to
  `created_at, task_id` — identical to Generation 15 behavior. Existing
  `durable_worker_service_test.py` passes unchanged.

## The loop, end to end

1. Agent chamber drafts a claim with confidence → Trinity Attested Agent seals
   it behind a value-causal witness.
2. Outcome lands → Brier ledger scores it → Calibrated Portfolio emits
   pursue / revisit / park with a funding multiplier.
3. `BrierAllocationActuator.allocate()` converts that into sealed decisions.
4. Decisions flow through `set_allocation()` onto queued tasks.
5. `claim()` hands lease-first work to enrolled workers first; overconfident
   programs ride adversarial-audit priority above standard leases; parked
   programs never get a worker.
6. Completions return as signed digests → Brier ledger updates → multipliers
   recompute. The market for research attention reprices itself.

## Validate

`PYTHONPATH=evolution/mesh python -B evolution/mesh/durable_worker_service_test.py`
`PYTHONPATH=evolution/mesh python -B evolution/mesh/brier_allocation_actuator_test.py`
`PYTHONPATH=evolution/mesh python -B evolution/mesh/brier_worker_allocation_test.py`

## Boundary

Allocation stamping is an operator-authenticated control path — it does not
bypass Ed25519 worker authentication, nonce replay protection, lease ownership,
or tenant/capability matching. A stamped priority can elevate or suppress a task
in the queue, but it cannot make an unauthorized worker receive it. Parked tasks
are skipped at claim time, not deleted: they remain queued and can be
re-stamped when calibration recovers.
