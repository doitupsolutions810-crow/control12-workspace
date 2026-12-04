"""Generation 16 framework-neutral authenticated API boundary.

The factory returns a WSGI application; it never opens a socket or starts a server.
"""
from __future__ import annotations
import json
import re
from typing import Callable
from worker_service import DurableWorkerService, WorkerServiceError

MAX_BODY_BYTES = 16_384

class GatewayError(ValueError):
    pass

def create_gateway(service: DurableWorkerService,
                   tenant_authenticator: Callable[[dict], str | None]):
    """Build a WSGI app. The injected authenticator must validate trusted identity."""
    if not callable(tenant_authenticator):
        raise GatewayError("tenant-authenticator-required")

    def app(environ, start_response):
        method = environ.get("REQUEST_METHOD", "GET").upper()
        path = environ.get("PATH_INFO", "")
        def respond(status, payload):
            body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            start_response(status, [("Content-Type", "application/json"),
                                    ("Content-Length", str(len(body))),
                                    ("Cache-Control", "no-store"),
                                    ("X-Content-Type-Options", "nosniff")])
            return [body]
        try:
            if method not in ("GET", "POST"):
                return respond("405 Method Not Allowed", {"error":"method-not-allowed"})
            if not path.startswith("/v1/"):
                return respond("404 Not Found", {"error":"not-found"})
            if method == "POST":
                if environ.get("CONTENT_TYPE", "").split(";",1)[0].strip().lower() != "application/json":
                    return respond("415 Unsupported Media Type", {"error":"application-json-required"})
                raw_length = environ.get("CONTENT_LENGTH", "")
                if not raw_length.isdigit() or int(raw_length) > MAX_BODY_BYTES:
                    return respond("413 Payload Too Large", {"error":"invalid-or-excessive-content-length"})
                raw = environ["wsgi.input"].read(int(raw_length))
                if len(raw) != int(raw_length):
                    return respond("400 Bad Request", {"error":"truncated-body"})
                try:
                    body = json.loads(raw)
                except (ValueError, UnicodeDecodeError):
                    return respond("400 Bad Request", {"error":"invalid-json"})
                if not isinstance(body, dict):
                    return respond("400 Bad Request", {"error":"json-object-required"})
            else:
                body = {}
            if path == "/v1/tasks" and method == "POST":
                tenant = tenant_authenticator(environ)
                if not isinstance(tenant, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", tenant):
                    return respond("401 Unauthorized", {"error":"tenant-authentication-required"})
                allowed = {"task_id","required_capabilities","payload_digest","idempotency_key"}
                if set(body) != allowed:
                    return respond("400 Bad Request", {"error":"invalid-task-fields"})
                result = service.submit(body["task_id"], tenant, body["required_capabilities"],
                                        body["payload_digest"], idempotency_key=body["idempotency_key"])
                return respond("202 Accepted", result)
            if path.startswith("/v1/tasks/") and method == "GET":
                tenant = tenant_authenticator(environ)
                if not isinstance(tenant, str):
                    return respond("401 Unauthorized", {"error":"tenant-authentication-required"})
                task_id = path[len("/v1/tasks/"):]
                if not task_id or "/" in task_id:
                    return respond("404 Not Found", {"error":"not-found"})
                return respond("200 OK", service.task_status(task_id, tenant))
            worker_routes = {
                "/v1/workers/claim": service.claim,
                "/v1/workers/heartbeat": service.heartbeat,
                "/v1/workers/complete": service.complete,
            }
            handler = worker_routes.get(path)
            if method == "POST" and handler:
                if set(body) != {"payload","signature"}:
                    return respond("400 Bad Request", {"error":"invalid-worker-envelope"})
                return respond("200 OK", handler(body))
            return respond("404 Not Found", {"error":"not-found"})
        except WorkerServiceError as exc:
            message = str(exc)
            if message in ("task-not-found",):
                return respond("404 Not Found", {"error":"not-found"})
            if message in ("worker-not-authorized","bad-worker-signature","worker-request-replay",
                           "worker-request-outside-time-window"):
                return respond("401 Unauthorized", {"error":"worker-authentication-failed"})
            return respond("400 Bad Request", {"error":message})
        except (KeyError, TypeError, ValueError):
            return respond("400 Bad Request", {"error":"invalid-request"})
        except Exception:
            return respond("500 Internal Server Error", {"error":"internal-error"})
    return app
