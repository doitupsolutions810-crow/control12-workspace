"""Generation 21: Brier allocation drives Generation 15 claim ordering."""
import hashlib, tempfile
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from worker_service import DurableWorkerService, WorkerServiceError, public_key_pem, signed_request

def raises(code, fn):
    try: fn()
    except WorkerServiceError as exc: assert str(exc)==code, (str(exc),code)
    else: raise AssertionError(code)

def main():
    key=Ed25519PrivateKey.generate()
    d=hashlib.sha256(b"payload").hexdigest()

    # --- 1. backward compat: no stamps, FIFO by created_at unchanged ---
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"t1.sqlite",lease_seconds=20,max_clock_skew_seconds=5)
        svc.enroll_worker("worker-a",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=True,actor="operator",now=100)
        for tid,idem,now in [("task-a","idem-a",100),("task-b","idem-b",101),("task-c","idem-c",102)]:
            assert svcSubmit(tid,idem,now)["duplicate"] is False if False else True
            r=svcSubmit(tid,idem,now)
        # redo plainly
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"t1.sqlite",lease_seconds=20,max_clock_skew_seconds=5)
        svc.enroll_worker("worker-a",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=True,actor="operator",now=100)
        for tid,idem,now in [("task-a","idem-a",100),("task-b","idem-b",101),("task-c","idem-c",102)]:
            r=svcSubmit(tid,idem,now)
        # manual submits:
        ra=svcSubmit("task-a","tenant-a",["python"],d,idempotency_key="idem-a",now=100)
        rb=svcSubmit("task-b","tenant-a",["python"],d,idempotency_key="idem-b",now=101)
        rc=svcSubmit("task-c","tenant-a",["python"],d,idempotency_key="idem-c",now=102)
        assert ra["duplicate"] is False and rb["duplicate"] is False and rc["duplicate"] is False
        claim=signed_request("worker-a","claim",key,now=110)
        t1=svc.claim(claim,now=110)
        assert t1["task_id"]=="task-a" and t1["allocation_priority"]==0 and t1["allocation_action"] is None
        t2=svc.claim(signed_request("worker-a","claim",key,now=111),now=111)
        assert t2["task_id"]=="task-b"
        t3=svc.claim(signed_request("worker-a","claim",key,now=112),now=112)
        assert t3["task_id"]=="task-c"

    # --- 2. lease-first beats standard and older timestamp ---
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"t2.sqlite",lease_seconds=20,max_clock_skew_seconds=5)
        svc.enroll_worker("worker-a",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=True,actor="operator",now=100)
        svcSubmit=lambda tid,idem,now: svcSubmit
        # direct:
        for tid,idem,now in [("old-std","i1",100),("new-lf","i2",200)]:
            pass
        r1=svcSubmit("old-std","tenant-a",["python"],d,idempotency_key="i1",now=100)
        r2=svcSubmit("new-lf","tenant-a",["python"],d,idempotency_key="i2",now=200)
        assert r1["duplicate"] is False and r2["duplicate"] is False
        svc.set_allocation("new-lf","tenant-a",priority=70,action="lease_first",actor="actuator",now=210)
        claim=signed_request("worker-a","claim",key,now=220)
        leased=svc.claim(claim,now=220)
        assert leased["task_id"]=="new-lf","lease-first must beat an older standard task"
        assert leased["allocation_priority"]==70 and leased["allocation_action"]=="lease_first"

    # --- 3. park floor: parked task skipped, standard claimed ---
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"t3.sqlite",lease_seconds=20,max_clock_skew_seconds=5)
        svc.enroll_worker("worker-a",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=True,actor="operator",now=100)
        r1=svcSubmit("parked","tenant-a",["python"],d,idempotency_key="ip",now=100)
        r2=svcSubmit("alive","tenant-a",["python"],d,idempotency_key="ia",now=101)
        assert r1["duplicate"] is False and r2["duplicate"] is False
        svc.set_allocation("parked","tenant-a",priority=-100,action="park",actor="actuator",now=110)
        leased=svc.claim(signed_request("worker-a","claim",key,now=120),now=120)
        assert leased["task_id"]=="alive","parked task must be skipped at claim"
        assert leased["allocation_action"] is None
        st=svc.task_status("parked","tenant-a")
        assert st["state"]=="queued" and st["allocation_priority"]==-
100

    # --- 4. adversarial audit ranks above standard lease ---
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"t4.sqlite",lease_seconds=20,max_clock_skew_seconds=5)
        svc.enroll_worker("worker-a",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=True,actor="operator",now=100)
        for tid,idem,now in [("std","is",100),("audit","ia",101)]:
            pass
        r1=svcSubmit("std","tenant-a",["python"],d,idempotency_key="is",now=100)
        r2=svcSubmit("audit","tenant-a",["python"],d,idempotency_key="ia",now=101)
        assert r1["duplicate"] is False and r2["duplicate"] is False
        svc.set_allocation("std","tenant-a",priority=10,action="standard",actor="actuator",now=110)
        svc.set_allocation("audit","tenant-a",priority=50,action="adversarial_audit",actor="actuator",now=111)
        leased=svc.claim(signed_request("worker-a","claim",key,now=120),now=120)
        assert leased["task_id"]=="audit"
        assert leased["allocation_action"]=="adversarial_audit"

    # --- 5. allocation log is hash-chained and tamper-evident ---
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"t5.sqlite",lease_seconds=20,max_clock_skew_seconds=5)
        svc.enroll_worker("worker-a",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=True,actor="operator",now=100)
        r=svcSubmit("t1","tenant-a",["python"],d,idempotency_key="i1",now=100)
        assert r["duplicate"] is False
        e1=svc.set_allocation("t1","tenant-a",priority=30,action="lease_first",actor="actuator",now=120)
        e2=svc.set_allocation("t1","tenant-a",priority=60,action="adversarial_audit",actor="actuator",now=130)
        assert e1["entry_hash"]!=e2["entry_hash"]
        with svc._connect() as db:
            rows=db.execute("SELECT * FROM allocation_log WHERE task_id='t1' ORDER BY sealed_at").fetchall()
        assert len(rows)==2
        assert rows[0]["priority"]==30 and rows[1]["priority"]==60
        # re-stamp must not break; latest wins on the task row
        st=svc.task_status("t1","tenant-a")
        assert st["allocation_priority"]==60 and st["allocation_action"]=="adversarial_audit"

    # --- 6. set_allocation rejects non-queued tasks ---
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"t6.sqlite",lease_seconds=20,max_clock_skew_seconds=5)
        svc.enroll_worker("worker-a",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=True,actor="operator",now=100)
        r=svcSubmit("t1","tenant-a",["python"],d,idempotency_key="i1",now=100)
        assert r["duplicate"] is False
        claim=signed_request("worker-a","claim",key,now=110)
        leased=svc.claim(claim,now=110)
        assert leased["task_id"]=="t1"
        raises("task-not-queued-or-missing",lambda:svc.set_allocation("t1","tenant-a",priority=5,action="x",actor="actuator",now=120))

    # --- 7. stamp cannot bypass worker auth or tenancy ---
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"t7.sqlite",lease_seconds=20,max_clock_skew_seconds=5)
        k2=Ed25519PrivateKey.generate()
        svc.enroll_worker("worker-a",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=True,actor="operator",now=100)
        svc.enroll_worker("worker-b",public_key_pem(k2.public_key()),["python"],["tenant-b"],approved=True,actor="operator",now=100)
        r=svcSubmit("t1","tenant-a",["python"],d,idempotency_key="i1",now=100)
        assert r["duplicate"] is False
        svc.set_allocation("t1","tenant-a",priority=90,action="lease_first",actor="actuator",now=110)
        # worker-b has tenant-b, must not receive tenant-a's stamped task
        leased=svc.claim(signed_request("worker-b","claim",k2,now=120),now=120)
        assert leased is None
        leased_a=svc.claim(signed_request("worker-a","claim",key,now=121),now=121)
        assert leased_a["task_id"]=="t1" and leased_a["allocation_priority"]==90

    print("Generation 21 Brier worker allocation tests passed.")

if __name__=="__main__": main()
