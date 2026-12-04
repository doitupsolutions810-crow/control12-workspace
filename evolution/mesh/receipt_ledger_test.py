"""Generation 18 durable receipt and sandbox contract regression tests."""
import hashlib
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from isolated_runtime import RuntimePolicy, SafeWorkerRuntime, public_key_pem
from receipt_ledger import (
    DurableExecutionReceiptVerifier,
    DurableReceiptError,
    FailClosedSandboxAdapter,
    IsolationProfile,
    ReceiptLedger,
    SandboxAdapterError,
)


def raises(code, fn, error_type=DurableReceiptError):
    try:
        fn()
    except error_type as exc:
        assert str(exc) == code, (str(exc), code)
    else:
        raise AssertionError(code)


def make_receipt():
    key = Ed25519PrivateKey.generate()
    policy = RuntimePolicy(
        allowed_workloads=frozenset({"sha256"}),
        max_input_bytes=128,
        max_output_bytes=128,
        max_runtime_ms=1000,
        allowed_tenants=frozenset({"tenant-a"}),
    )
    runtime = SafeWorkerRuntime("worker-18", key, policy)
    artifact = b"receipt-ledger-payload"
    digest = hashlib.sha256(artifact).hexdigest()
    receipt = runtime.execute(
        task_id="task-18",
        tenant_id="tenant-a",
        workload="sha256",
        artifact=artifact,
        expected_input_digest=digest,
        now=500,
    )
    return key, runtime, receipt, digest


def verify_args(runtime, receipt, digest):
    return {
        "expected_task_id": "task-18",
        "expected_tenant_id": "tenant-a",
        "expected_input_digest": digest,
        "expected_policy_digest": runtime.policy_digest,
        "now": 500,
    }


def main():
    with tempfile.TemporaryDirectory() as tmp:
        key, runtime, receipt, digest = make_receipt()
        database = Path(tmp) / "receipts.sqlite"
        ledger = ReceiptLedger(database)
        verifier = DurableExecutionReceiptVerifier(
            {"worker-18": public_key_pem(key.public_key())}, ledger,
            max_clock_skew_seconds=5,
        )
        accepted = verifier.verify(receipt, **verify_args(runtime, receipt, digest))
        assert accepted["verified"] is True
        assert accepted["event_id"] == 1
        assert ledger.verify_chain()["valid"] is True

        # A new verifier process sees the persisted nonce and rejects replay.
        restarted = DurableExecutionReceiptVerifier(
            {"worker-18": public_key_pem(key.public_key())}, ReceiptLedger(database),
            max_clock_skew_seconds=5,
        )
        raises(
            "execution-receipt-replay",
            lambda: restarted.verify(receipt, **verify_args(runtime, receipt, digest)),
        )
        rows = ledger.events_for_task("task-18", "tenant-a")
        assert len(rows) == 1 and rows[0]["payload"]["worker_id"] == "worker-18"
        assert ledger.events_for_task("task-18", "tenant-b") == []
        raises(
            "invalid-ledger-limit",
            lambda: ledger.events_for_task("task-18", "tenant-a", limit=0),
        )

        # The SQL-level append-only guard blocks accidental row mutation.
        db = sqlite3.connect(database)
        try:
            try:
                db.execute("UPDATE receipt_events SET tenant_id='tenant-b' WHERE event_id=1")
            except sqlite3.IntegrityError:
                pass
            else:
                raise AssertionError("append-only trigger did not block update")
        finally:
            db.close()

        # Simulate privileged database tampering; the hash chain must detect it.
        tampered_db = Path(tmp) / "tampered.sqlite"
        tampered_ledger = ReceiptLedger(tampered_db)
        tampered_verifier = DurableExecutionReceiptVerifier(
            {"worker-18": public_key_pem(key.public_key())}, tampered_ledger,
            max_clock_skew_seconds=5,
        )
        tampered_verifier.verify(receipt, **verify_args(runtime, receipt, digest))
        db = sqlite3.connect(tampered_db)
        try:
            db.execute("DROP TRIGGER receipt_events_no_update")
            db.execute("UPDATE receipt_events SET tenant_id='tenant-b' WHERE event_id=1")
            db.commit()
        finally:
            db.close()
        assert tampered_ledger.verify_chain()["valid"] is False

        # Concurrent verification of one receipt yields one durable acceptance.
        concurrent_db = Path(tmp) / "concurrent.sqlite"
        concurrent_ledger = ReceiptLedger(concurrent_db)
        def attempt(_):
            candidate = DurableExecutionReceiptVerifier(
                {"worker-18": public_key_pem(key.public_key())},
                concurrent_ledger, max_clock_skew_seconds=5,
            )
            try:
                candidate.verify(receipt, **verify_args(runtime, receipt, digest))
                return "accepted"
            except DurableReceiptError as exc:
                return str(exc)
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(attempt, range(8)))
        assert outcomes.count("accepted") == 1, outcomes
        assert outcomes.count("execution-receipt-replay") == 7, outcomes
        assert ReceiptLedger(concurrent_db).verify_chain()["events"] == 1

        # Scope and signature checks happen before the durable insert.
        fresh_db = Path(tmp) / "scope.sqlite"
        scope_verifier = DurableExecutionReceiptVerifier(
            {"worker-18": public_key_pem(key.public_key())}, ReceiptLedger(fresh_db)
        )
        bad_args = dict(verify_args(runtime, receipt, digest))
        bad_args["expected_tenant_id"] = "tenant-b"
        raises("receipt-scope-mismatch", lambda: scope_verifier.verify(receipt, **bad_args))
        forged = {"payload": receipt["payload"], "signature": "0" * 128}
        raises(
            "invalid-execution-receipt",
            lambda: scope_verifier.verify(forged, **verify_args(runtime, receipt, digest)),
        )
        assert ReceiptLedger(fresh_db).verify_chain()["events"] == 0

        # The OS boundary never silently falls back to host execution.
        profile = IsolationProfile(
            image_digest="sha256:" + "a" * 64,
            seccomp_profile_digest="b" * 64,
        )
        adapter = FailClosedSandboxAdapter(profile)
        try:
            adapter.preflight()
        except SandboxAdapterError as exc:
            assert str(exc) == "sandbox-backend-unavailable"
        else:
            raise AssertionError("missing sandbox backend must fail closed")

        class ReadyProbe:
            def inspect(self, selected):
                return {
                    "ready": True,
                    "profile_digest": selected.profile_digest,
                    "backend_id": "test-probe-only",
                    "process_isolated": True,
                    "network_disabled": True,
                    "read_only_rootfs": True,
                    "no_new_privileges": True,
                    "non_root": True,
                    "resource_limits_enforced": True,
                }

        result = FailClosedSandboxAdapter(profile, ReadyProbe()).preflight()
        assert result["ready"] is True
        assert result["preflight_only"] is True
        assert result["execution_started"] is False
        try:
            IsolationProfile(
                image_digest="sha256:" + "a" * 64,
                seccomp_profile_digest="b" * 64,
                network_disabled=False,
            )
        except SandboxAdapterError as exc:
            assert str(exc) == "unsafe-isolation-profile-network-disabled"
        else:
            raise AssertionError("unsafe profile must be rejected")

    print("Generation 18 durable receipt and sandbox contract tests passed.")


if __name__ == "__main__":
    main()
