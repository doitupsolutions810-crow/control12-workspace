"""Deterministic regression tests for Generations 9-14."""
import hashlib
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from evolution_platform import *
def raises(code,fn):
    try:fn()
    except PlatformError as e:assert str(e)==code,(str(e),code)
    else:raise AssertionError(code)
def main():
    s=MeshScheduler();s.register_node("worker-a",["python"]);s.register_node("worker-b",["build"])
    s.submit("one","tenant-a",["python"]);s.submit("two","tenant-a",["build"],["one"])
    assert [x["task_id"] for x in s.plan()]==["one","two"]
    raises("unknown-or-cyclic-dependency",lambda:s.submit("bad","tenant-a",[],["missing"]))
    policy=SandboxPolicy(5,30);d=policy.authorize("test",2,10)
    assert policy.simulate(d,hashlib.sha256(b"x").hexdigest())["host_execution"] is False
    assert not policy.authorize("shell",1,1)["allowed"]
    assert not policy.authorize("test",1,1,["only-one"],True)["allowed"]
    intel=MeshIntelligence(10,3)
    for x in [10,11,9,10,10,11,9,10]:intel.observe("cpu",x)
    assert intel.observe("cpu",100)["anomaly"] is True
    rc=RecoveryCoordinator(2);p=rc.propose("tenant-a","worker-a","cp-1",["verify-integrity"])
    assert not rc.approve(p,"steward-1",p.digest)["authorized_for_manual_review"]
    assert rc.approve(p,"steward-2",p.digest)["authorized_for_manual_review"]
    raises("approval-plan-digest-mismatch",lambda:rc.approve(p,"steward-3","0"*64))
    c=TenantApplicationCatalog();c.publish("tenant-a","app-a","owner",{}, "developer")
    c.publish("tenant-b","app-b","owner",{}, "developer")
    c.publish("tenant-b","private-app","owner",{}, "developer", visibility="private")
    assert len(c.list_tenant("tenant-a"))==1
    raises("app-not-found",lambda:c.get("tenant-b","private-app","viewer"))
    raises("publisher-role-required",lambda:c.publish("tenant-a","bad","owner",{},"viewer"))
    f=FederationDirectory();k=Ed25519PrivateKey.generate()
    f.enroll_peer("peer-a",public_pem(k),["health-read"],True)
    assert f.verify_exchange(sign_exchange("peer-a",["health-read"],k))["accepted"]
    raises("federation-capability-escalation",lambda:f.verify_exchange(sign_exchange("peer-a",["admin-write"],k)))
    raises("federation-operator-approval-required",lambda:f.enroll_peer("peer-b",public_pem(Ed25519PrivateKey.generate()),[],False))
    print("Generations 9-14 tests passed.")
if __name__=="__main__":main()
