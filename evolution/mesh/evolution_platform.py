"""Generations 9-14 integrated reference control plane; no host execution or remote dispatch."""
import hashlib, hmac, json, math, re, time, uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any, Iterable, Mapping
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

class PlatformError(ValueError): pass
def ident(v, label="identifier"):
    if not isinstance(v,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}",v): raise PlatformError("invalid-"+label)
    return v
def canonical(v): return json.dumps(dict(v),sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()

# Gen9: capability-aware dependency DAG planner. Plans, never dispatches.
@dataclass
class WorkItem:
    task_id:str; tenant_id:str; capabilities:frozenset; dependencies:tuple; digest:str; state:str="queued"
class MeshScheduler:
    def __init__(self): self.tasks={}; self.nodes={}
    def register_node(self,node,capabilities): self.nodes[ident(node,"node-id")]=frozenset(ident(x,"capability") for x in capabilities)
    def submit(self,task,tenant,capabilities,dependencies=(),payload=None):
        task,tenant=ident(task,"task-id"),ident(tenant,"tenant-id")
        if task in self.tasks: raise PlatformError("duplicate-task")
        deps=tuple(dependencies)
        if any(d not in self.tasks for d in deps): raise PlatformError("unknown-or-cyclic-dependency")
        item=WorkItem(task,tenant,frozenset(capabilities),deps,hashlib.sha256(canonical(payload or {})).hexdigest())
        self.tasks[task]=item
        try: self._check_cycles()
        except Exception: del self.tasks[task]; raise
        return item
    def _check_cycles(self):
        seen=set(); active=set()
        def visit(k):
            if k in active: raise PlatformError("task-dependency-cycle")
            if k in seen:return
            active.add(k)
            for d in self.tasks[k].dependencies: visit(d)
            active.remove(k); seen.add(k)
        for k in self.tasks: visit(k)
    def plan(self):
        done={k for k,v in self.tasks.items() if v.state=="completed"}; pending={k for k,v in self.tasks.items() if v.state=="queued"}; out=[]
        while pending:
            ready=sorted(k for k in pending if set(self.tasks[k].dependencies)<=done)
            if not ready: break
            moved=False
            for k in ready:
                t=self.tasks[k]; choices=sorted(n for n,c in self.nodes.items() if t.capabilities<=c)
                if choices:
                    t.state="planned"; out.append({"task_id":k,"tenant_id":t.tenant_id,"node_id":choices[0]}); pending.remove(k); done.add(k); moved=True
            if not moved: break
        return out

# Gen10: fail-closed allowlist and budgeted simulation; intentionally no subprocess/host API.
class SandboxPolicy:
    ALLOWED={"inspect","test","build-artifact","dry-run","analyze"}
    def __init__(self,max_steps=20,max_runtime=300): self.max_steps=max_steps; self.max_runtime=max_runtime
    def authorize(self,action,steps,runtime,approved_by=(),privileged=False):
        if action not in self.ALLOWED:return {"allowed":False,"reason":"action-not-allowlisted"}
        if not (1<=steps<=self.max_steps and 1<=runtime<=self.max_runtime):return {"allowed":False,"reason":"resource-budget-exceeded"}
        if privileged and len(set(approved_by))<2:return {"allowed":False,"reason":"two-distinct-approvals-required"}
        return {"allowed":True,"reason":"policy-approved-simulation-only"}
    def simulate(self,decision,input_digest):
        if not decision["allowed"]:raise PlatformError(decision["reason"])
        if not re.fullmatch(r"[0-9a-f]{64}",input_digest):raise PlatformError("invalid-input-digest")
        return {"status":"simulated","input_digest":input_digest,"output_digest":hashlib.sha256((input_digest+"simulation").encode()).hexdigest(),"host_execution":False}

# Gen11: bounded, explainable baseline anomaly detection and simple trend estimates.
class MeshIntelligence:
    def __init__(self,window=20,threshold=3.0):
        if window<5 or threshold<=0:raise PlatformError("invalid-intelligence-configuration")
        self.window=window; self.threshold=threshold; self.samples=defaultdict(lambda:deque(maxlen=window))
    def observe(self,signal,value):
        signal=ident(signal,"signal")
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value):raise PlatformError("finite-numeric-sample-required")
        h=self.samples[signal]; old=list(h); mean=sum(old)/len(old) if len(old)>=4 else None
        sd=math.sqrt(sum((x-mean)**2 for x in old)/len(old)) if mean is not None else None
        z=abs(value-mean)/sd if sd and sd>1e-9 else (0 if mean is None or value==mean else float("inf"))
        anomaly=mean is not None and z>=self.threshold; h.append(float(value))
        return {"signal":signal,"value":float(value),"baseline_mean":mean,"z_score":z,"anomaly":anomaly,"sample_count":len(h)}
    def forecast(self,signal):
        a=list(self.samples.get(signal,()))
        if len(a)<2:return {"trend":"insufficient-data","samples":len(a)}
        slope=(a[-1]-a[0])/(len(a)-1)
        return {"trend":"rising" if slope>0 else "falling" if slope<0 else "stable","slope_per_sample":slope,"samples":len(a)}

# Gen12: digest-bound recovery proposal; distinct stewards authorize manual review only.
@dataclass(frozen=True)
class RecoveryPlan:
    plan_id:str; tenant_id:str; node_id:str; checkpoint_id:str; actions:tuple; digest:str
class RecoveryCoordinator:
    ALLOWED={"restore-verified-checkpoint","rejoin-node","rebuild-index","verify-integrity"}
    def __init__(self,threshold=2):
        if threshold<2:raise PlatformError("recovery-approval-threshold-must-be-at-least-two")
        self.threshold=threshold; self.approvals=defaultdict(set)
    def propose(self,tenant,node,checkpoint,actions):
        tenant,node,checkpoint=ident(tenant),ident(node),ident(checkpoint); actions=tuple(actions)
        if not actions or any(a not in self.ALLOWED for a in actions):raise PlatformError("recovery-action-not-allowlisted")
        core={"tenant":tenant,"node":node,"checkpoint":checkpoint,"actions":actions}; digest=hashlib.sha256(canonical(core)).hexdigest()
        return RecoveryPlan("rp-"+digest[:24],tenant,node,checkpoint,actions,digest)
    def approve(self,plan,steward,plan_digest):
        steward=ident(steward,"steward-id")
        if not hmac.compare_digest(plan.digest,plan_digest):raise PlatformError("approval-plan-digest-mismatch")
        self.approvals[plan.plan_id].add(steward); n=len(self.approvals[plan.plan_id])
        return {"approvals":n,"threshold":self.threshold,"authorized_for_manual_review":n>=self.threshold,"execution_started":False}

# Gen13: tenant-keyed app catalog with publisher RBAC and strict tenant-scoped queries.
class TenantApplicationCatalog:
    def __init__(self):self.apps={}
    def publish(self,tenant,app,owner,metadata,role,visibility="tenant"):
        tenant,app,owner=ident(tenant),ident(app),ident(owner)
        if role not in {"tenant-admin","developer"}:raise PlatformError("publisher-role-required")
        if visibility not in {"private","tenant"}:raise PlatformError("unsupported-visibility")
        key=(tenant,app)
        if key in self.apps:raise PlatformError("app-already-published")
        self.apps[key]={"tenant_id":tenant,"app_id":app,"owner_id":owner,"visibility":visibility,"metadata":dict(metadata)}
        return self.apps[key]
    def get(self,tenant,app,requester_role):
        v=self.apps.get((ident(tenant),ident(app)))
        if v is None or (v["visibility"]=="private" and requester_role not in {"tenant-admin","developer"}):raise PlatformError("app-not-found")
        return v
    def list_tenant(self,tenant):return sorted((v for (t,_),v in self.apps.items() if t==ident(tenant)),key=lambda x:x["app_id"])

# Gen14: approved Ed25519 peers and capability-scoped signed exchange; no remote invocation.
def public_pem(key):
    return key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()
class FederationDirectory:
    def __init__(self):self.peers={}
    def enroll_peer(self,peer,public_key,capabilities,approved):
        if approved is not True:raise PlatformError("federation-operator-approval-required")
        peer=ident(peer,"peer-id")
        try:key=serialization.load_pem_public_key(public_key.encode())
        except Exception as e:raise PlatformError("invalid-peer-key") from e
        if not isinstance(key,Ed25519PublicKey):raise PlatformError("ed25519-peer-key-required")
        if peer in self.peers:raise PlatformError("peer-already-enrolled")
        self.peers[peer]=(public_key,frozenset(capabilities))
    def verify_exchange(self,envelope):
        try:
            p,s=envelope["payload"],envelope["signature"]; peer=ident(p["peer_id"],"peer-id")
            pem,caps=self.peers[peer]; requested=frozenset(p["capabilities"])
            if not requested<=caps:raise PlatformError("federation-capability-escalation")
            serialization.load_pem_public_key(pem.encode()).verify(bytes.fromhex(s),canonical(p))
        except PlatformError:raise
        except Exception as e:raise PlatformError("untrusted-or-invalid-federation-envelope") from e
        return {"accepted":True,"peer_id":peer,"capabilities":sorted(requested),"remote_execution":False}
def sign_exchange(peer,capabilities,key,nonce=None):
    p={"peer_id":ident(peer,"peer-id"),"capabilities":sorted(capabilities),"nonce":nonce or uuid.uuid4().hex,"issued_at":int(time.time())}
    return {"payload":p,"signature":key.sign(canonical(p)).hex()}
