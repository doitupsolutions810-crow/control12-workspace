"""Generation 17 isolated runtime policy, artifact, and receipt tests."""
import hashlib
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from isolated_runtime import (
    ExecutionReceiptVerifier, RuntimePolicy, RuntimePolicyError, SafeWorkerRuntime,
    public_key_pem, verify_output_digest,
)


def raises(code, fn):
    try:
        fn()
    except RuntimePolicyError as exc:
        assert str(exc) == code, (str(exc), code)
    else:
        raise AssertionError(code)


def main():
    key = Ed25519PrivateKey.generate()
    policy = RuntimePolicy(allowed_workloads=frozenset({"sha256", "json-validate"}),
                           max_input_bytes=128, max_output_bytes=128,
                           max_runtime_ms=1000, allowed_tenants=frozenset({"tenant-a"}))
    runtime = SafeWorkerRuntime("worker-17", key, policy)

    artifact = b'{"z":2,"a":1}'
    digest = hashlib.sha256(artifact).hexdigest()
    receipt = runtime.execute(task_id="task-17", tenant_id="tenant-a",
                              workload="json-validate", artifact=artifact,
                              expected_input_digest=digest, now=500)
    output = receipt["output"]
    assert output == b'{"a":1,"z":2}'
    assert verify_output_digest(receipt, output)

    verifier = ExecutionReceiptVerifier({"worker-17": public_key_pem(key)}, max_clock_skew_seconds=5)
    checked = verifier.verify(receipt, expected_task_id="task-17", expected_tenant_id="tenant-a",
                              expected_input_digest=digest, expected_policy_digest=runtime.policy_digest,
                              now=500)
    assert checked["verified"] is True
    raises("execution-receipt-replay", lambda: verifier.verify(
        receipt, expected_task_id="task-17", expected_tenant_id="tenant-a",
        expected_input_digest=digest, expected_policy_digest=runtime.policy_digest, now=500))

    raises("tenant-not-allowed", lambda: runtime.execute(
        task_id="task-18", tenant_id="tenant-b", workload="sha256", artifact=b"x",
        expected_input_digest=hashlib.sha256(b"x").hexdigest(), now=500))
    raises("workload-not-allowed", lambda: runtime.execute(
        task_id="task-19", tenant_id="tenant-a", workload="python",
        artifact=b"x", expected_input_digest=hashlib.sha256(b"x").hexdigest(), now=500))
    raises("input-digest-mismatch", lambda: runtime.execute(
        task_id="task-20", tenant_id="tenant-a", workload="sha256", artifact=b"x",
        expected_input_digest="0" * 64, now=500))
    raises("input-budget-exceeded", lambda: runtime.execute(
        task_id="task-21", tenant_id="tenant-a", workload="sha256", artifact=b"x" * 129,
        expected_input_digest=hashlib.sha256(b"x" * 129).hexdigest(), now=500))
    raises("artifact-must-be-bytes", lambda: runtime.execute(
        task_id="task-22", tenant_id="tenant-a", workload="sha256", artifact="../etc/passwd",
        expected_input_digest=hashlib.sha256(b"../etc/passwd").hexdigest(), now=500))
    raises("invalid-json-artifact", lambda: runtime.execute(
        task_id="task-23", tenant_id="tenant-a", workload="json-validate", artifact=b"{",
        expected_input_digest=hashlib.sha256(b"{").hexdigest(), now=500))
    assert not verify_output_digest(receipt, b"tampered")
    raises("receipt-scope-mismatch", lambda: ExecutionReceiptVerifier(
        {"worker-17": public_key_pem(key)}).verify(
            receipt, expected_task_id="other-task", expected_tenant_id="tenant-a",
            expected_input_digest=digest, expected_policy_digest=runtime.policy_digest, now=500))

    forged = {"payload": dict(receipt["payload"]), "signature": "00", "output": output}
    raises("invalid-execution-receipt", lambda: ExecutionReceiptVerifier(
        {"worker-17": public_key_pem(key)}).verify(
            forged, expected_task_id="task-17", expected_tenant_id="tenant-a",
            expected_input_digest=digest, expected_policy_digest=runtime.policy_digest, now=500))
    print("Generation 17 isolated worker runtime tests passed.")


if __name__ == "__main__":
    main()
