"""Generation 19 rootless Podman OCI adapter and durable worker bridge.

The adapter launches only a digest-pinned, pre-installed worker image and a fixed
entrypoint. It never invokes a shell, accepts a caller-supplied command, pulls images,
mounts host paths, or falls back to host execution.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import selectors
import shutil
import signal
import subprocess
import time
import uuid
from pathlib import Path
from typing import Mapping

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from isolated_runtime import RuntimePolicy, canonical_bytes
from receipt_ledger import (
    DurableExecutionReceiptVerifier,
    DurableReceiptError,
    IsolationProfile,
    ReceiptLedger,
    SandboxAdapterError,
)
from worker_service import DurableWorkerService, signed_request


class OCIExecutionError(ValueError):
    """The OCI worker could not safely execute or attest a bounded workload."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _public_pem(key: Ed25519PrivateKey) -> str:
    return key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("ascii")


def _run_bounded(
    argv: list[str],
    *,
    input_bytes: bytes | None,
    timeout_seconds: float,
    max_stdout_bytes: int,
    max_stderr_bytes: int = 65_536,
) -> tuple[int, bytes, bytes]:
    """Run argv without a shell, with bounded pipes, a deadline, and group kill."""
    if not argv or any(not isinstance(item, str) or "\x00" in item for item in argv):
        raise OCIExecutionError("invalid-runtime-arguments")
    if timeout_seconds <= 0 or max_stdout_bytes < 1 or max_stderr_bytes < 1:
        raise OCIExecutionError("invalid-runtime-bounds")

    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        close_fds=True,
        start_new_session=True,
    )
    selector = selectors.DefaultSelector()
    stdout = bytearray()
    stderr = bytearray()
    sent = 0
    stdin_open = input_bytes is not None
    deadline = time.monotonic() + timeout_seconds

    def stop_group() -> None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError:
            try:
                proc.kill()
            except ProcessLookupError:
                pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

    try:
        assert proc.stdout is not None and proc.stderr is not None
        for stream, label in ((proc.stdout, "stdout"), (proc.stderr, "stderr")):
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ, label)

        if input_bytes is not None:
            assert proc.stdin is not None
            os.set_blocking(proc.stdin.fileno(), False)
            if input_bytes:
                selector.register(proc.stdin, selectors.EVENT_WRITE, "stdin")
            else:
                proc.stdin.close()
                stdin_open = False

        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise OCIExecutionError("oci-runtime-timeout")

            events = selector.select(min(remaining, 0.1))
            for key, _ in events:
                label = key.data
                if label == "stdin":
                    try:
                        view = memoryview(input_bytes)[sent:]
                        written = os.write(key.fileobj.fileno(), view[:65_536])
                        sent += written
                    except BrokenPipeError:
                        sent = len(input_bytes)
                    if sent >= len(input_bytes):
                        selector.unregister(key.fileobj)
                        key.fileobj.close()
                        stdin_open = False
                    continue

                chunk = os.read(key.fileobj.fileno(), 65_536)
                if not chunk:
                    selector.unregister(key.fileobj)
                    key.fileobj.close()
                    continue
                target = stdout if label == "stdout" else stderr
                maximum = max_stdout_bytes if label == "stdout" else max_stderr_bytes
                target.extend(chunk)
                if len(target) > maximum:
                    raise OCIExecutionError("oci-runtime-output-limit-exceeded")

        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise OCIExecutionError("oci-runtime-timeout")
        return_code = proc.wait(timeout=remaining)
        return return_code, bytes(stdout), bytes(stderr)
    except (OCIExecutionError, OSError, subprocess.TimeoutExpired):
        stop_group()
        raise
    finally:
        if stdin_open and proc.stdin is not None:
            try:
                proc.stdin.close()
            except OSError:
                pass
        selector.close()
        for stream in (proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass


class PodmanOCIAdapter:
    """Rootless Podman runner for the fixed Control12 worker-image protocol.

    The pinned image must provide /usr/local/bin/control12-worker. It reads one
    JSON request from stdin and writes one JSON response to stdout. The image is
    trusted by digest and is never pulled by this adapter.
    """

    ENTRYPOINT = "/usr/local/bin/control12-worker"
    ALLOWED_WORKLOADS = frozenset({"sha256", "json-validate"})

    def __init__(
        self,
        *,
        worker_id: str,
        private_key: Ed25519PrivateKey,
        policy: RuntimePolicy,
        profile: IsolationProfile,
        image_reference: str,
        seccomp_profile_path: str | Path,
        receipt_ledger: ReceiptLedger,
        podman_binary: str = "podman",
    ):
        if not isinstance(private_key, Ed25519PrivateKey):
            raise OCIExecutionError("ed25519-private-key-required")
        if not isinstance(policy, RuntimePolicy):
            raise OCIExecutionError("runtime-policy-required")
        if not isinstance(profile, IsolationProfile):
            raise OCIExecutionError("isolation-profile-required")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", worker_id):
            raise OCIExecutionError("invalid-worker-id")
        if not policy.allowed_workloads <= self.ALLOWED_WORKLOADS:
            raise OCIExecutionError("unsupported-oci-workload-policy")
        if not isinstance(image_reference, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._/:+-]*@sha256:[0-9a-f]{64}",
            image_reference,
        ):
            raise OCIExecutionError("immutable-image-reference-required")
        if not image_reference.endswith("@" + profile.image_digest):
            raise OCIExecutionError("image-reference-profile-digest-mismatch")
        if not isinstance(podman_binary, str) or not podman_binary:
            raise OCIExecutionError("invalid-podman-binary")

        self.worker_id = worker_id
        self.private_key = private_key
        self.policy = policy
        self.profile = profile
        self.image_reference = image_reference
        self.seccomp_profile_path = Path(seccomp_profile_path)
        self.receipt_ledger = receipt_ledger
        self.podman_binary = podman_binary
        self._policy_digest = _sha256(canonical_bytes({
            "allowed_workloads": sorted(policy.allowed_workloads),
            "max_input_bytes": policy.max_input_bytes,
            "max_output_bytes": policy.max_output_bytes,
            "max_runtime_ms": policy.max_runtime_ms,
            "allowed_tenants": sorted(policy.allowed_tenants),
        }))

    def _seccomp_path(self) -> Path:
        if self.seccomp_profile_path.is_symlink():
            raise SandboxAdapterError("seccomp-profile-symlink-rejected")
        try:
            resolved = self.seccomp_profile_path.resolve(strict=True)
            stat = resolved.stat()
            contents = resolved.read_bytes()
        except OSError as exc:
            raise SandboxAdapterError("seccomp-profile-unavailable") from exc
        if not resolved.is_file():
            raise SandboxAdapterError("seccomp-profile-not-regular-file")
        if stat.st_mode & 0o022:
            raise SandboxAdapterError("seccomp-profile-writable-by-group-or-world")
        if _sha256(contents) != self.profile.seccomp_profile_digest:
            raise SandboxAdapterError("seccomp-profile-digest-mismatch")
        return resolved

    def _binary(self) -> str:
        resolved = shutil.which(self.podman_binary)
        if resolved is None:
            raise SandboxAdapterError("podman-runtime-unavailable")
        return resolved

    def _engine_info(self, binary: str) -> dict:
        code, stdout, _ = _run_bounded(
            [binary, "info", "--format", "json"],
            input_bytes=None,
            timeout_seconds=5,
            max_stdout_bytes=1_048_576,
        )
        if code != 0:
            raise SandboxAdapterError("podman-info-failed")
        try:
            data = json.loads(stdout.decode("utf-8"))
            host = data["host"]
            security = host["security"]
        except (ValueError, KeyError, TypeError, UnicodeError) as exc:
            raise SandboxAdapterError("podman-info-malformed") from exc
        if security.get("rootless") is not True:
            raise SandboxAdapterError("rootless-podman-required")
        if host.get("cgroupVersion") != "v2":
            raise SandboxAdapterError("cgroup-v2-required")
        manager = host.get("cgroupManager")
        if not isinstance(manager, str) or manager.lower() in {"", "disabled", "none"}:
            raise SandboxAdapterError("active-cgroup-manager-required")
        controllers = host.get("cgroupControllers")
        if not isinstance(controllers, list) or not {
            "cpu", "memory", "pids"
        } <= set(controllers):
            raise SandboxAdapterError("required-cgroup-controllers-unavailable")
        return {
            "rootless": True,
            "cgroup_version": "v2",
            "cgroup_manager": manager,
            "cgroup_controllers": sorted(controllers),
        }

    def preflight(self) -> dict:
        """Inspect a rootless engine, local digest-pinned image, and seccomp bytes."""
        binary = self._binary()
        seccomp_path = self._seccomp_path()
        engine = self._engine_info(binary)
        code, _, _ = _run_bounded(
            [binary, "image", "exists", self.image_reference],
            input_bytes=None,
            timeout_seconds=10,
            max_stdout_bytes=65_536,
        )
        if code != 0:
            raise SandboxAdapterError("digest-pinned-image-not-present-locally")
        return {
            "ready": True,
            "backend": "podman-rootless",
            "backend_binary": binary,
            "worker_id": self.worker_id,
            "image_digest": self.profile.image_digest,
            "profile_digest": self.profile.profile_digest,
            "seccomp_profile_digest": self.profile.seccomp_profile_digest,
            "seccomp_profile_path": str(seccomp_path),
            **engine,
            "host_execution_fallback": False,
        }

    def _container_argv(self, binary: str, name: str, seccomp_path: Path) -> list[str]:
        profile = self.profile
        cpu_count = profile.cpu_quota_micros / 100_000
        return [
            binary, "run",
            "--rm",
            "--interactive",
            "--pull=never",
            "--name", name,
            "--network=none",
            "--read-only",
            "--cap-drop=all",
            "--security-opt=no-new-privileges",
            "--security-opt=seccomp=" + str(seccomp_path),
            "--memory=" + str(profile.memory_limit_bytes),
            "--cpus=" + format(cpu_count, ".2f"),
            "--pids-limit=" + str(profile.pids_limit),
            "--user=65532:65532",
            "--userns=private",
            "--pid=private",
            "--ipc=private",
            "--uts=private",
            "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=16777216",
            "--entrypoint=" + self.ENTRYPOINT,
            self.image_reference,
        ]

    def execute(
        self,
        *,
        task_id: str,
        tenant_id: str,
        workload: str,
        artifact: bytes,
        expected_input_digest: str,
        now: int | None = None,
    ) -> dict:
        """Run one allowlisted workload in OCI and persist a host-signed receipt."""
        if not isinstance(task_id, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", task_id
        ):
            raise OCIExecutionError("invalid-task-id")
        if not isinstance(tenant_id, str) or not re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", tenant_id
        ):
            raise OCIExecutionError("invalid-tenant-id")
        if self.policy.allowed_tenants and tenant_id not in self.policy.allowed_tenants:
            raise OCIExecutionError("tenant-not-allowed")
        if workload not in self.policy.allowed_workloads or workload not in self.ALLOWED_WORKLOADS:
            raise OCIExecutionError("workload-not-allowed")
        if not isinstance(artifact, bytes):
            raise OCIExecutionError("artifact-must-be-bytes")
        if len(artifact) > self.policy.max_input_bytes:
            raise OCIExecutionError("input-budget-exceeded")
        actual_input_digest = _sha256(artifact)
        if expected_input_digest != actual_input_digest:
            raise OCIExecutionError("input-digest-mismatch")

        evidence = self.preflight()
        seccomp_path = Path(evidence["seccomp_profile_path"])
        name = "c12-mesh-" + uuid.uuid4().hex
        request = json.dumps({
            "protocol_version": 1,
            "workload": workload,
            "artifact_b64": base64.b64encode(artifact).decode("ascii"),
        }, sort_keys=True, separators=(",", ":")).encode("ascii")
        timeout = min(
            self.profile.wall_timeout_seconds,
            self.policy.max_runtime_ms / 1000.0,
        )
        started = time.monotonic()
        stdout_limit = ((self.policy.max_output_bytes + 2) // 3) * 4 + 65_536
        command = self._container_argv(evidence["backend_binary"], name, seccomp_path)
        try:
            code, stdout, _ = _run_bounded(
                command,
                input_bytes=request,
                timeout_seconds=timeout,
                max_stdout_bytes=stdout_limit,
            )
        except OCIExecutionError as exc:
            self._cleanup_container(evidence["backend_binary"], name)
            if str(exc) == "oci-runtime-timeout":
                raise OCIExecutionError("workload-wall-time-limit-exceeded") from exc
            raise
        if code != 0:
            self._cleanup_container(evidence["backend_binary"], name)
            raise OCIExecutionError("oci-container-execution-failed")

        elapsed_ms = int((time.monotonic() - started) * 1000)
        if elapsed_ms > self.policy.max_runtime_ms:
            self._cleanup_container(evidence["backend_binary"], name)
            raise OCIExecutionError("runtime-budget-exceeded")
        try:
            response = json.loads(stdout.decode("utf-8"))
            encoded_output = response["output_b64"]
            if not isinstance(encoded_output, str):
                raise ValueError("output-not-string")
            output = base64.b64decode(encoded_output, validate=True)
        except (ValueError, KeyError, TypeError, UnicodeError) as exc:
            self._cleanup_container(evidence["backend_binary"], name)
            raise OCIExecutionError("oci-worker-response-invalid") from exc
        if len(output) > self.policy.max_output_bytes:
            raise OCIExecutionError("output-budget-exceeded")

        issued_at = int(time.time() if now is None else now)
        payload = {
            "worker_id": self.worker_id,
            "task_id": task_id,
            "tenant_id": tenant_id,
            "workload": workload,
            "input_digest": actual_input_digest,
            "output_digest": _sha256(output),
            "policy_digest": self._policy_digest,
            "issued_at": issued_at,
            "nonce": uuid.uuid4().hex,
            "status": "completed",
            "runtime_ms": elapsed_ms,
            "input_bytes": len(artifact),
            "output_bytes": len(output),
            "runtime_backend": "podman-rootless",
            "runtime_image_digest": self.profile.image_digest,
            "runtime_profile_digest": self.profile.profile_digest,
        }
        signature = self.private_key.sign(canonical_bytes(payload)).hex()
        receipt = {"payload": payload, "signature": signature}
        try:
            accepted = DurableExecutionReceiptVerifier(
                {self.worker_id: _public_pem(self.private_key)},
                self.receipt_ledger,
                max_clock_skew_seconds=60,
            ).verify(
                receipt,
                expected_task_id=task_id,
                expected_tenant_id=tenant_id,
                expected_input_digest=actual_input_digest,
                expected_policy_digest=self._policy_digest,
                now=issued_at,
            )
        except DurableReceiptError as exc:
            raise OCIExecutionError("durable-receipt-persistence-failed") from exc
        return {
            "output": output,
            "receipt": receipt,
            "ledger_event": accepted,
            "runtime": {
                "backend": "podman-rootless",
                "image_digest": self.profile.image_digest,
                "profile_digest": self.profile.profile_digest,
                "runtime_ms": elapsed_ms,
            },
        }

    @staticmethod
    def _cleanup_container(binary: str, name: str) -> None:
        """Best-effort bounded cleanup after interruption; never invokes a shell."""
        try:
            _run_bounded(
                [binary, "rm", "--force", name],
                input_bytes=None,
                timeout_seconds=5,
                max_stdout_bytes=16_384,
                max_stderr_bytes=16_384,
            )
        except (OCIExecutionError, OSError):
            pass


class DurableWorkerExecutionBridge:
    """Connect a signed Gen15 claim to OCI execution and signed queue completion.

    Artifact bytes must be supplied by a separately authenticated artifact store.
    The bridge verifies them against the queue's digest before invoking the adapter.
    """

    def __init__(
        self,
        service: DurableWorkerService,
        adapter: PodmanOCIAdapter,
    ):
        self.service = service
        self.adapter = adapter

    def execute_claimed(
        self,
        claim: Mapping[str, object],
        artifact: bytes,
        *,
        workload: str,
        now: int | None = None,
    ) -> dict:
        try:
            task_id = claim["task_id"]
            tenant_id = claim["tenant_id"]
            lease_token = claim["lease_token"]
            expected_digest = claim["payload_digest"]
            required = claim["required_capabilities"]
        except (KeyError, TypeError) as exc:
            raise OCIExecutionError("malformed-worker-claim") from exc
        if not isinstance(required, list) or workload not in required:
            raise OCIExecutionError("claimed-workload-capability-mismatch")
        if not isinstance(lease_token, str) or not lease_token:
            raise OCIExecutionError("claim-lease-token-required")
        if not isinstance(artifact, bytes) or _sha256(artifact) != expected_digest:
            raise OCIExecutionError("claimed-artifact-digest-mismatch")

        result = self.adapter.execute(
            task_id=task_id,
            tenant_id=tenant_id,
            workload=workload,
            artifact=artifact,
            expected_input_digest=expected_digest,
            now=now,
        )
        completion = signed_request(
            self.adapter.worker_id,
            "complete",
            self.adapter.private_key,
            now=now,
            task_id=task_id,
            lease_token=lease_token,
            result_digest=result["receipt"]["payload"]["output_digest"],
        )
        try:
            queue_result = self.service.complete(completion, now=now)
        except Exception as exc:
            raise OCIExecutionError("worker-queue-completion-failed") from exc
        return {
            **result,
            "queue_completion": queue_result,
        }
