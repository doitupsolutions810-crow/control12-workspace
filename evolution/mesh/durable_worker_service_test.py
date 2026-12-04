"""Generation 15 queue authentication, tenancy, leases, and replay tests."""
import hashlib, tempfile
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from worker_service import DurableWorkerService, WorkerServiceError, public_key_pem, signed_request

def raises(code, fn):
    try: fn()
    except WorkerServiceError as exc: assert str(exc)==code, (str(exc),code)
    else: raise AssertionError(code)

def main():
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"queue.sqlite",lease_seconds=20,max_clock_skew_seconds=5)
        key=Ed25519PrivateKey.generate()
        svc.enroll_worker("worker-a",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=True,actor="operator",now=100)
        raises("operator-approval-required",lambda:svc.enroll_worker("worker-b",public_key_pem(key.public_key()),["python"],["tenant-a"],approved=False,actor="operator",now=100))
        digest=hashlib.sha256(b"payload").hexdigest()
        assert svc.submit("task-a","tenant-a",["python"],digest,idempotency_key="idem-a",now=100)["duplicate"] is False
        assert svc.submit("task-a","tenant-a",["python"],digest,idempotency_key="idem-a",now=100)["duplicate"] is True
        raises("idempotency-key-conflict",lambda:svc.submit("task-x","tenant-a",["python"],"0"*64,idempotency_key="idem-a",now=100))
        claim=signed_request("worker-a","claim",key,now=100)
        task=svc.claim(claim,now=100)
        assert task["task_id"]=="task-a" and "payload" not in task
        raises("worker-request-replay",lambda:svc.claim(claim,now=100))
        hb=signed_request("worker-a","heartbeat",key,now=101,task_id="task-a",lease_token=task["lease_token"])
        assert svc.heartbeat(hb,now=101)["lease_until"]==121
        result=hashlib.sha256(b"result").hexdigest()
        done=signed_request("worker-a","complete",key,now=102,task_id="task-a",lease_token=task["lease_token"],result_digest=result)
        assert svc.complete(done,now=102)["state"]=="completed"
        assert svc.task_status("task-a","tenant-a")["result_digest"]==result
        raises("task-not-found",lambda:svc.task_status("task-a","tenant-b"))
        raises("bad-worker-signature",lambda:svc.claim({"payload":claim["payload"],"signature":"00"},now=100))
        svc.submit("task-b","tenant-a",["python"],digest,idempotency_key="idem-b",now=103)
        claim2=signed_request("worker-a","claim",key,now=103)
        lease=svc.claim(claim2,now=103)
        svc.disable_worker("worker-a",approved=True,actor="operator")
        assert svc.task_status("task-b","tenant-a")["state"]=="queued"
        raises("worker-not-authorized",lambda:svc.claim(signed_request("worker-a","claim",key,now=104),now=104))
    print("Generation 15 durable worker service tests passed.")

if __name__=="__main__": main()
