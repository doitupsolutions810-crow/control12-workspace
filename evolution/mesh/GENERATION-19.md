# Generation 19 — Rootless OCI Worker Adapter

Generation 19 adds an opt-in rootless Podman adapter for the two Generation 17 built-in workloads and connects successful executions to Generation 18 durable receipts and the Generation 15 worker queue.

## Included

- Rootless Podman is mandatory. Preflight checks the engine's rootless mode, cgroup v2, active cgroup manager, and cpu, memory, and pids controllers.
- The worker image must already exist locally and be addressed by a repository-qualified immutable image reference ending in the digest matching the isolation profile. Image pulling is disabled.
- The configured seccomp profile is a regular, non-symlink, non-group/world-writable file whose bytes must match the configured SHA-256 digest.
- A fixed image entrypoint receives a bounded JSON request over stdin and returns base64 output over stdout. The caller cannot provide an executable, command, mount, environment variable, or image entrypoint.
- Container arguments enforce no network, read-only root filesystem, all capabilities dropped, no-new-privileges, non-root UID/GID, private user/PID/IPC/UTS namespaces, seccomp, memory/CPU/PID limits, and a bounded no-exec temporary filesystem.
- Host-side pipe output is capped, process-group wall time is enforced, and interrupted container cleanup is attempted without a shell.
- Successful outputs receive worker-signed receipts persisted through the Generation 18 ledger.
- A bridge validates claimed artifact digests, invokes OCI execution, and completes the Generation 15 queue with a signed result digest.

## Worker image protocol

The pinned image must contain the fixed executable:

/usr/local/bin/control12-worker

It reads one JSON object from stdin:

    {"protocol_version":1,"workload":"sha256","artifact_b64":"..."}

It writes one JSON object to stdout:

    {"output_b64":"..."}

Only sha256 and json-validate are accepted. The image digest is an operator-provisioned trust root; this repository does not build, publish, or implicitly pull that image. The container entrypoint must implement the documented protocol correctly and should be built from a minimal, reproducible base with no package manager, shell, network client, or extra binaries.

## Enablement

Install rootless Podman with cgroup v2 and delegated cpu, memory, and pids controllers. Provision the reviewed worker image and seccomp profile on the worker host through a separate trusted deployment process. Configure:

- The exact image reference ending in the digest in the Generation 18 isolation profile.
- The local path to the seccomp profile whose bytes match its configured digest.
- A tenant/workload-limited RuntimePolicy.
- An existing Generation 18 ReceiptLedger and an operator-enrolled Generation 15 worker identity using the same Ed25519 key.

The adapter performs no execution unless every preflight condition succeeds. A missing engine, non-rootless engine, unavailable cgroup controller, missing local image, or mismatched seccomp file fails closed. It never falls back to the host.

## Validation and boundaries

Run:

    PYTHONPATH=evolution/mesh python -B evolution/mesh/oci_worker_adapter_test.py

CI uses a fake Podman executable to inspect the exact argv and exercise the protocol, receipt persistence, and worker-queue integration. This tests the adapter contract, not a live kernel/container runtime. A production deployment still needs a controlled worker-host rehearsal and independent validation of the actual image, seccomp profile, cgroup enforcement, namespace isolation, process cleanup, and container escape resistance.

The adapter is opt-in and is not started by CI or by the web gateway. No Podman service, worker host, registry credential, image, seccomp profile, or production listener is provisioned by this generation. The receipt is signed by the host worker supervisor after it accepts the container output; it is not a hardware-backed attestation from inside the container.
