"""Run one fixed, harmless OCI smoke workload on a provisioned rootless Podman host."""
from __future__ import annotations
import hashlib, json, os, re, tempfile
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from isolated_runtime import RuntimePolicy
from oci_worker_adapter import PodmanOCIAdapter
from receipt_ledger import IsolationProfile, ReceiptLedger

def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit("required-host-configuration-missing:" + name)
    return value

def main() -> None:
    image = required_env("C12_WORKER_IMAGE")
    seccomp_path = Path(required_env("C12_SECCOMP_PROFILE"))
    seccomp_digest = required_env("C12_SECCOMP_SHA256").lower()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:+-]*@sha256:[0-9a-f]{64}", image):
        raise SystemExit("worker-image-must-be-digest-pinned")
    if not re.fullmatch(r"[0-9a-f]{64}", seccomp_digest):
        raise SystemExit("seccomp-sha256-must-be-64-lowercase-hex")
    profile = IsolationProfile(
        image_digest=image.rsplit("@", 1)[1],
        seccomp_profile_digest=seccomp_digest,
        memory_limit_bytes=134_217_728, cpu_quota_micros=100_000,
        pids_limit=32, wall_timeout_seconds=8,
    )
    policy = RuntimePolicy(
        allowed_workloads=frozenset({"sha256"}), max_input_bytes=1024,
        max_output_bytes=1024, max_runtime_ms=2000,
        allowed_tenants=frozenset({"host-rehearsal"}),
    )
    key = Ed25519PrivateKey.generate()
    artifact = b"CONTROL12-GENERATION-20-ROOTLESS-OCI-SMOKE-v1"
    input_digest = hashlib.sha256(artifact).hexdigest()
    expected_output = hashlib.sha256(artifact).hexdigest().encode("ascii")
    with tempfile.TemporaryDirectory(prefix="control12-oci-rehearsal-") as directory:
        ledger = ReceiptLedger(Path(directory) / "receipts.sqlite")
        adapter = PodmanOCIAdapter(
            worker_id="host-rehearsal-worker", private_key=key,
            policy=policy, profile=profile, image_reference=image,
            seccomp_profile_path=seccomp_path, receipt_ledger=ledger,
        )
        preflight = adapter.preflight()
        result = adapter.execute(
            task_id="generation-20-smoke", tenant_id="host-rehearsal",
            workload="sha256", artifact=artifact,
            expected_input_digest=input_digest,
        )
        chain = ledger.verify_chain()
        if result.get("output") != expected_output:
            raise SystemExit("live-container-output-mismatch")
        if chain.get("valid") is not True or chain.get("events") != 1:
            raise SystemExit("live-receipt-ledger-verification-failed")
        payload = result["receipt"]["payload"]
        if payload.get("runtime_backend") != "podman-rootless":
            raise SystemExit("unexpected-runtime-backend")
        print(json.dumps({
            "status":"passed", "backend":preflight["backend"],
            "rootless":preflight["rootless"],
            "cgroup_version":preflight["cgroup_version"],
            "cgroup_manager":preflight["cgroup_manager"],
            "cgroup_controllers":preflight["cgroup_controllers"],
            "worker_image_digest":profile.image_digest,
            "seccomp_profile_digest":profile.seccomp_profile_digest,
            "profile_digest":profile.profile_digest,
            "workload":"sha256", "output_digest":payload["output_digest"],
            "receipt_ledger":chain, "host_execution_fallback":False,
        }, sort_keys=True))

if __name__ == "__main__":
    main()
