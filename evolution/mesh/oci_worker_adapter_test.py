"""Generation 19 rootless Podman adapter and durable worker bridge tests."""
import base64
import hashlib
import json
import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from isolated_runtime import RuntimePolicy
from oci_worker_adapter import (
    DurableWorkerExecutionBridge,
    OCIExecutionError,
    PodmanOCIAdapter,
)
from receipt_ledger import IsolationProfile, ReceiptLedger
from worker_service import DurableWorkerService, public_key_pem, signed_request


def raises(code, fn, error_type=OCIExecutionError):
    try:
        fn()
    except error_type as exc:
        assert str(exc) == code, (str(exc), code)
    else:
        raise AssertionError(code)


FAKE_PODMAN = r'''#!/usr/bin/env python3
import base64
import hashlib
import json
import os
import sys

args = sys.argv[1:]
mode = os.environ.get("C12_FAKE_PODMAN_MODE", "ready")
log = os.environ.get("C12_FAKE_PODMAN_LOG")
if log:
    with open(log, "a", encoding="utf-8") as stream:
        stream.write(json.dumps(args) + "\n")

if args[:2] == ["info", "--format"]:
    if mode == "not-rootless":
        print(json.dumps({"host": {"security": {"rootless": False}}}))
    else:
        print(json.dumps({"host": {
            "security": {"rootless": True},
            "cgroupVersion": "v2",
            "cgroupManager": "systemd",
            "cgroupControllers": ["cpu", "memory", "pids"],
        }}))
    raise SystemExit(0)
if args[:2] == ["image", "exists"]:
    raise SystemExit(0)
if args[:2] == ["rm", "--force"]:
    raise SystemExit(0)
if args and args[0] == "run":
    if mode == "nonzero":
        print("container failed", file=sys.stderr)
        raise SystemExit(23)
    request = json.loads(sys.stdin.read())
    artifact = base64.b64decode(request["artifact_b64"])
    workload = request["workload"]
    if workload == "sha256":
        output = hashlib.sha256(artifact).hexdigest().encode("ascii")
    elif workload == "json-validate":
        output = json.dumps(json.loads(artifact), sort_keys=True, separators=(",", ":")).encode()
    else:
        raise SystemExit(24)
    print(json.dumps({"output_b64": base64.b64encode(output).decode("ascii")}))
    raise SystemExit(0)
raise SystemExit(25)
'''


def make_adapter(tmp: Path, *, mode="ready"):
    binary = tmp / "podman-fake"
    binary.write_text(FAKE_PODMAN, encoding="utf-8")
    binary.chmod(0o755)
    seccomp = tmp / "seccomp.json"
    seccomp.write_text('{"defaultAction":"SCMP_ACT_ERRNO"}', encoding="utf-8")
    seccomp.chmod(0o644)
    seccomp_digest = hashlib.sha256(seccomp.read_bytes()).hexdigest()
    image_digest = "a" * 64
    profile = IsolationProfile(
        image_digest="sha256:" + image_digest,
        seccomp_profile_digest=seccomp_digest,
        memory_limit_bytes=134_217_728,
        cpu_quota_micros=100_000,
        pids_limit=32,
        wall_timeout_seconds=5,
    )
    key = Ed25519PrivateKey.generate()
    policy = RuntimePolicy(
        allowed_workloads=frozenset({"sha256", "json-validate"}),
        max_input_bytes=4096,
        max_output_bytes=4096,
        max_runtime_ms=2000,
        allowed_tenants=frozenset({"tenant-19"}),
    )
    ledger = ReceiptLedger(tmp / "receipt-ledger.sqlite")
    image = "registry.example/control12-worker@sha256:" + image_digest
    adapter = PodmanOCIAdapter(
        worker_id="worker-19",
        private_key=key,
        policy=policy,
        profile=profile,
        image_reference=image,
        seccomp_profile_path=seccomp,
        receipt_ledger=ledger,
        podman_binary=str(binary),
    )
    os.environ["C12_FAKE_PODMAN_MODE"] = mode
    os.environ["C12_FAKE_PODMAN_LOG"] = str(tmp / "podman-argv.jsonl")
    return adapter, key, ledger, tmp / "podman-argv.jsonl"


def main():
    old_mode = os.environ.get("C12_FAKE_PODMAN_MODE")
    old_log = os.environ.get("C12_FAKE_PODMAN_LOG")
    try:
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            adapter, key, ledger, log_path = make_adapter(tmp)
            artifact = b"bounded-artifact"
            input_digest = hashlib.sha256(artifact).hexdigest()
            preflight = adapter.preflight()
            assert preflight["ready"] is True
            assert preflight["rootless"] is True
            assert preflight["cgroup_version"] == "v2"

            result = adapter.execute(
                task_id="task-19",
                tenant_id="tenant-19",
                workload="sha256",
                artifact=artifact,
                expected_input_digest=input_digest,
                now=700,
            )
            expected_output = hashlib.sha256(artifact).hexdigest().encode("ascii")
            assert result["output"] == expected_output
            assert result["receipt"]["payload"]["runtime_backend"] == "podman-rootless"
            assert result["ledger_event"]["event_id"] == 1
            assert ledger.verify_chain()["valid"] is True

            commands = [json.loads(line) for line in log_path.read_text().splitlines()]
            run = next(item for item in commands if item and item[0] == "run")
            joined = " ".join(run)
            for required in (
                "--pull=never",
                "--network=none",
                "--read-only",
                "--cap-drop=all",
                "--security-opt=no-new-privileges",
                "--memory=134217728",
                "--cpus=1.00",
                "--pids-limit=32",
                "--user=65532:65532",
                "--userns=private",
                "--pid=private",
                "--ipc=private",
                "--uts=private",
                "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=16777216",
                "--entrypoint=/usr/local/bin/control12-worker",
            ):
                assert required in joined, required
            assert "--privileged" not in joined
            assert adapter.image_reference in run

            queue_path = tmp / "queue.sqlite"
            queue = DurableWorkerService(queue_path)
            queue.enroll_worker(
                "worker-19", public_key_pem(key.public_key()),
                ["sha256"], ["tenant-19"], approved=True, actor="operator-19", now=699,
            )
            queue.submit(
                "task-bridge", "tenant-19", ["sha256"], input_digest,
                idempotency_key="idem-bridge", now=699,
            )
            claim = queue.claim(
                signed_request("worker-19", "claim", key, now=700), now=700
            )
            bridged = DurableWorkerExecutionBridge(queue, adapter).execute_claimed(
                claim, artifact, workload="sha256", now=700
            )
            assert bridged["queue_completion"]["state"] == "completed"
            assert queue.task_status("task-bridge", "tenant-19")["state"] == "completed"
            assert bridged["ledger_event"]["event_id"] == 2
            assert ledger.verify_chain()["events"] == 2

            os.environ["C12_FAKE_PODMAN_MODE"] = "not-rootless"
            raises(
                "rootless-podman-required",
                lambda: adapter.execute(
                    task_id="task-no-rootless", tenant_id="tenant-19",
                    workload="sha256", artifact=artifact,
                    expected_input_digest=input_digest, now=700,
                ),
                error_type=Exception,
            )

            seccomp = tmp / "seccomp.json"
            seccomp.write_text('{"defaultAction":"SCMP_ACT_ALLOW"}', encoding="utf-8")
            os.environ["C12_FAKE_PODMAN_MODE"] = "ready"
            raises(
                "seccomp-profile-digest-mismatch",
                lambda: adapter.preflight(),
                error_type=Exception,
            )
            raises(
                "image-reference-profile-digest-mismatch",
                lambda: PodmanOCIAdapter(
                    worker_id="worker-19", private_key=key, policy=adapter.policy,
                    profile=adapter.profile,
                    image_reference="registry.example/other@sha256:" + "b" * 64,
                    seccomp_profile_path=seccomp, receipt_ledger=ledger,
                    podman_binary=str(tmp / "podman-fake"),
                ),
            )
    finally:
        if old_mode is None:
            os.environ.pop("C12_FAKE_PODMAN_MODE", None)
        else:
            os.environ["C12_FAKE_PODMAN_MODE"] = old_mode
        if old_log is None:
            os.environ.pop("C12_FAKE_PODMAN_LOG", None)
        else:
            os.environ["C12_FAKE_PODMAN_LOG"] = old_log

    print("Generation 19 rootless OCI adapter tests passed.")


if __name__ == "__main__":
    main()
