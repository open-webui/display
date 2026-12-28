"""Serve a credential-free bootstrap on a dedicated virtual host at the existing root."""

import json
import os
import re
from urllib.parse import urlsplit

from starlette.requests import HTTPConnection
from starlette.responses import HTMLResponse, Response


def origin(name: str) -> str:
    value = os.getenv(name, "").rstrip("/")
    if not value:
        return ""
    url = urlsplit(value)
    if (not url.hostname or not re.fullmatch(r"[a-z0-9.-]+", url.hostname)
            or url.hostname.endswith(".") or url.username is not None
            or url.scheme != "https" and not (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1"))):
        raise RuntimeError(f"{name} must be an HTTPS origin or an HTTP loopback origin")
    port = "" if url.port in (None, 443 if url.scheme == "https" else 80) else f":{url.port}"
    canonical = f"{url.scheme}://{url.hostname}{port}"
    if value != canonical:
        raise RuntimeError(f"{name} must be a canonical origin without a path, credentials or query")
    return canonical


VIEWER = origin("PORTAL_VIEWER_ORIGIN")
TRUSTED = origin("PORTAL_TRUSTED_ORIGIN")
if bool(VIEWER) != bool(TRUSTED) or (TRUSTED and urlsplit(TRUSTED).hostname == urlsplit(VIEWER).hostname):
    raise RuntimeError("Configure both PORTAL_VIEWER_ORIGIN and PORTAL_TRUSTED_ORIGIN with different hostnames")


def is_viewer(request: HTTPConnection) -> bool:
    return bool(TRUSTED and request.headers.get("host", "").lower() == urlsplit(VIEWER).netloc
                and request.headers.get("origin") == VIEWER)


def bootstrap() -> HTMLResponse:
    # Never inject application code into the viewer document. The host document
    # accepts one message from its configured parent and retains its own origin.
    return HTMLResponse(f"""<!doctype html><meta charset="utf-8">
<script>
(() => {{
  const viewer = {json.dumps(VIEWER)};
  function start(event) {{
    if (event.source !== parent || event.origin !== viewer || typeof event.data?.document !== 'string') return;
    removeEventListener('message', start);
    document.open();
    document.write(event.data.document);
    document.close();
  }}
  if (parent !== window) {{
    addEventListener('message', start);
    parent.postMessage('portal:bootstrap', viewer);
  }}
}})();
</script>""", headers={
        "Content-Security-Policy": f"frame-ancestors {VIEWER}",
        "Cache-Control": "no-store",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "Origin-Agent-Cluster": "?1",
    })


class OriginIsolation:
    """The app host never serves admin, files, API, MCP or SSE traffic."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if TRUSTED and scope["type"] in ("http", "websocket"):
            request = HTTPConnection(scope)
            host = (request.url.hostname or "").lower().rstrip(".")
            if host == urlsplit(TRUSTED).hostname:
                if scope["type"] == "websocket":
                    await send({"type": "websocket.close"})
                    return
                response = Response(status_code=404)
                if (scope["method"] == "GET" and scope["path"] == "/"
                        and request.headers.get("host", "").lower() == urlsplit(TRUSTED).netloc):
                    response = bootstrap()
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
