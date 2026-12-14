"""Only allowlisted metadata reaches logs; never payloads, URLs or exceptions."""
import asyncio
from datetime import datetime, timezone
import json
import logging
from time import perf_counter
from uuid import uuid4

logger = logging.getLogger("app.requests")
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)

CONTENT_SECURITY_POLICY = (
    b"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    b"font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; "
    b"form-action 'self'; frame-ancestors 'none'"
)
SECURITY_HEADERS = {
    b"x-content-type-options": b"nosniff",
    b"x-frame-options": b"DENY",
    b"referrer-policy": b"no-referrer",
}


class RequestBoundary:
    def __init__(self, app, settings):
        self.app, self.settings = app, settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id, started = uuid4().hex, perf_counter()
        status, sent, complete, failed, transport_failed = 500, False, False, False, False

        async def safe_send(message):
            nonlocal status, sent, complete, transport_failed
            if message["type"] == "http.response.start":
                path = scope["path"]
                headers = dict(SECURITY_HEADERS)
                headers[b"x-request-id"] = request_id.encode()
                if not (self.settings.environment == "dev" and path in {"/docs", "/redoc"}):
                    headers[b"content-security-policy"] = CONTENT_SECURITY_POLICY
                if self.settings.is_hosted:
                    headers[b"strict-transport-security"] = b"max-age=31536000; includeSubDomains"
                if path.startswith("/api/") or path in {"/healthz", "/readyz"}:
                    headers[b"cache-control"] = b"no-store"
                if path.startswith("/api/"):
                    headers[b"x-app-version"] = self.settings.version.encode()
                message = {**message, "headers": [(k, v) for k, v in message.get("headers", [])
                                                  if k.lower() not in headers] + list(headers.items())}
            try:
                await send(message)
            except BaseException:
                transport_failed = True
                raise
            if message["type"] == "http.response.start":
                status, sent = message["status"], True
            elif message["type"] == "http.response.body" and not message.get("more_body", False):
                complete = True

        try:
            await self.app(scope, receive, safe_send)
        except asyncio.CancelledError:
            failed = True
            raise
        except Exception:
            failed = True
            # Starlette rethrows after its generic 500. Do not emit an unsafe traceback.
            if not sent and not transport_failed:
                try:
                    await safe_send({
                        "type": "http.response.start",
                        "status": 500,
                        "headers": [(b"content-type", b"text/plain; charset=utf-8")],
                    })
                    body = b"" if scope["method"] == "HEAD" else b"Internal Server Error"
                    await safe_send({"type": "http.response.body", "body": body})
                except Exception:
                    pass
        finally:
            failed = failed or not complete or status >= 500
            if scope["path"].startswith("/api/") or status >= 400 or failed:
                route = getattr(scope.get("route"), "path", None)
                # The route template is code-owned; never log raw paths or query strings.
                logger.info(json.dumps({"schema_version": 1,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "request_id": request_id, "app_version": self.settings.version,
                    "environment": self.settings.environment,
                    "method": scope["method"] if scope["method"] in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"} else "OTHER",
                    "route": route, "status": status,
                    "duration_ms": round((perf_counter() - started) * 1000, 3),
                    "outcome": "error" if failed else "rejected" if status >= 400 else "success"}))
