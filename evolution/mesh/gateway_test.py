"""Generation 16 WSGI gateway tests; no socket or server is started."""
import hashlib, io, json, tempfile
from pathlib import Path
from worker_service import DurableWorkerService, public_key_pem, signed_request\nfrom cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from gateway import create_gateway

def request(app, method, path, payload=None, tenant="tenant-x", content_type="application/json"):
    raw=b"" if payload is None else json.dumps(payload).encode()
    env={"REQUEST_METHOD":method,"PATH_INFO":path,"CONTENT_TYPE":content_type,
         "CONTENT_LENGTH":str(len(raw)),"wsgi.input":io.BytesIO(raw),"HTTP_X_TEST_TENANT":tenant}
    result={}
    def start(status, headers): result.update(status=status,headers=dict(headers))
    body=b"".join(app(env,start))
    result["body"]=json.loads(body)
    return result

def main():
    with tempfile.TemporaryDirectory() as tmp:
        svc=DurableWorkerService(Path(tmp)/"gateway.sqlite")
        app=create_gateway(svc,lambda env: env.get("HTTP_X_TEST_TENANT"))
        payload={"task_id":"gateway-task","required_capabilities":["digest"],
                 "payload_digest":hashlib.sha256(b"x").hexdigest(),"idempotency_key":"gateway-key"}
        r=request(app,"POST","/v1/tasks",payload)
        assert r["status"].startswith("202"),r
        assert request(app,"GET","/v1/tasks/gateway-task",tenant="other")["status"].startswith("404")
        assert request(app,"POST","/v1/tasks",payload,tenant="")["status"].startswith("401")
        assert request(app,"POST","/v1/tasks",payload,content_type="text/plain")["status"].startswith("415")
        assert request(app,"PUT","/v1/tasks",payload)["status"].startswith("405")
        assert request(app,"POST","/v1/tasks",{"unexpected":True})["status"].startswith("400")
        assert request(app,"GET","/not-v1")["status"].startswith("404")
        assert r["headers"]["Cache-Control"]=="no-store"
        # Worker API cannot claim without an enrolled, signed worker identity.
        key=Ed25519PrivateKey.generate()\n        envelope=signed_request("not-enrolled","claim",key)\n        assert request(app,"POST","/v1/workers/claim",envelope)["status"].startswith("401")
        # The gateway factory itself is inert and does not create a listener.
    print("Generation 16 authenticated API boundary tests passed.")

if __name__=="__main__": main()
