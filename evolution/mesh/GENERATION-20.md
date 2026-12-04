# Generation 20 — live rootless OCI host rehearsal

This generation adds an explicitly dispatched self-hosted GitHub Actions rehearsal. It does not provision a host or register a runner. The job remains queued until an operator installs and registers a dedicated Linux runner with labels: self-hosted, linux, control12, rootless-podman.

## Host configuration

Set these Actions variables after provisioning the host:
- C12_WORKER_IMAGE — fully qualified local image reference ending in @sha256:<64 lowercase hex digits>
- C12_SECCOMP_PROFILE — absolute path on the runner to the reviewed seccomp JSON file
- C12_SECCOMP_SHA256 — SHA-256 digest of that exact seccomp file

The image must already be present locally. The adapter uses --pull=never. Do not expose a Podman socket to untrusted jobs, register this runner for untrusted pull requests, or share it with general-purpose CI.

## Rehearsal

Run “Rootless OCI host rehearsal” manually. It checks rootless Podman, cgroup v2 and cpu/memory/pids controllers, verifies the local digest-pinned image and seccomp file, then runs exactly one fixed sha256 smoke workload in the container. The script generates an ephemeral Ed25519 key and temporary SQLite receipt ledger, checks the returned digest and verifies the ledger hash chain, then removes the temporary directory.

No caller-supplied task, artifact, command, image, workload, or secret key is accepted. The only workload is a fixed public test string. No production tenant, queue claim, persistent ledger, or production worker key is used.

## Evidence and limits

A successful run demonstrates that this specific runner and pre-provisioned image completed the bounded smoke test with the configured rootless Podman and seccomp settings. It does not prove container escape resistance, kernel hardening, hardware attestation, multi-tenant isolation, long-term availability, or production readiness. Preserve the workflow run and separately review the host, image build provenance, seccomp policy, and runner isolation before production onboarding.

The workflow intentionally fails closed when host labels, variables, Podman, cgroup controllers, image, or seccomp configuration are absent or invalid.
