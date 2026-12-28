import asyncio
import json
import logging
import os
import re
import secrets
import shutil
import socket
import tempfile
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from html import unescape
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote, unquote, urlsplit

import filetype
import urllib3
import uvicorn
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Request, Response, Security, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError, model_validator

from . import trusted
from .media import FORMATS, MediaRequest, ViewerMedia
from .notifications import EventFilter, EventPage, Notifications, Timestamp, configuration
from .viewer import MAX_OVERLAYS, Layer, Message, OverlayId, Registration, Session, Target, Viewer, ViewerReport


@asynccontextmanager
async def lifespan(_app: object) -> AsyncIterator[None]:
    if persist:
        if history_dir.is_symlink():
            raise RuntimeError("History directory cannot be a symlink")
        history_dir.mkdir(mode=0o700, exist_ok=True)
        for path in history_dir.glob("*.json"):
            if not re.fullmatch(r"[1-9][0-9]*", path.stem) or path.is_symlink() or not path.is_file():
                continue
            try:
                data = SavedScreen.model_validate_json(path.read_bytes())
                revision = int(path.stem)
                history[revision] = history_entry(revision, path.stat().st_mtime, data)
            except (OSError, ValueError):
                logging.warning("Skipping unreadable screen %s", path)
        if active_file.is_file() and not active_file.is_symlink():
            try:
                revision = int(active_file.read_text())
                data = read_revision(revision)
                posted = active_file.stat().st_mtime
                show(data.content, posted + data.duration if data.duration else None, revision)
            except (OSError, ValueError, HTTPException):
                logging.warning("Could not restore the saved screen")
    notifications.start()
    try:
        yield
    finally:
        await notifications.stop()
        if timer:
            timer.cancel()
        for tab in list(tabs.values()):
            tab.close()


app = FastAPI(title="Portal", redoc_url=None, lifespan=lifespan)
app.add_middleware(trusted.OriginIsolation)
frontend = Path(__file__).with_name("build")
app.mount("/_app", StaticFiles(directory=frontend / "_app", check_dir=False))
files = Path(os.getenv("PORTAL_DATA", "data"))
files.mkdir(exist_ok=True, parents=True)
persist = os.getenv("PORTAL_PERSIST", "1").lower() not in {"0", "false", "off", "no"}
history_dir = files / "history"
active_file = history_dir / "current"

PORTAL_HISTORY_LIMIT = int(os.getenv("PORTAL_HISTORY_LIMIT", "50"))
if PORTAL_HISTORY_LIMIT < 1:
    raise RuntimeError("PORTAL_HISTORY_LIMIT must be positive")
MAX_HTML_MB = int(os.getenv("MAX_HTML_MB", "2"))
MAX_UPLOAD_MIB = int(os.getenv("MAX_UPLOAD_MIB", "500"))
MAX_UPLOAD = MAX_UPLOAD_MIB * 1024 * 1024
if MAX_HTML_MB < 1 or MAX_UPLOAD_MIB < 1:
    raise RuntimeError("MAX_HTML_MB and MAX_UPLOAD_MIB must be positive integers")

proxy_hosts = {h.strip().lower() for h in os.getenv("PORTAL_PROXY_ALLOWED_HOSTS", "*").split(",") if h.strip()}
if proxy_hosts != {"*"} and not all(re.fullmatch(r"[a-z0-9.-]+", host) for host in proxy_hosts):
    raise RuntimeError("PORTAL_PROXY_ALLOWED_HOSTS must contain exact hostnames separated by commas")
proxy_headers = json.loads(os.getenv("PORTAL_PROXY_HEADERS", "{}"))
if not isinstance(proxy_headers, dict) or not all(
    re.fullmatch(r"[a-z0-9.-]+", host) and isinstance(headers, dict) and all(isinstance(v, str) for v in headers.values())
    for host, headers in proxy_headers.items()
):
    raise RuntimeError("PORTAL_PROXY_HEADERS must map exact hostnames to request headers")
MAX_PROXY_BYTES = int(os.getenv("MAX_PROXY_MB", "2")) * 1_000_000
if MAX_PROXY_BYTES < 1:
    raise RuntimeError("MAX_PROXY_MB must be positive")

extensions = os.getenv("ALLOWED_EXTENSIONS", "mp4,png,jpg,jpeg,gif,webp,mp3,m4a,wav,ogg,flac,aac")
allowed = {ext.strip().lower().lstrip(".") for ext in extensions.split(",")}
if not all(re.fullmatch(r"[a-z0-9]+", ext) for ext in allowed):
    raise RuntimeError("ALLOWED_EXTENSIONS must be a comma-separated list of file extensions")
filename = re.compile(r"[\w-][\w .-]{0,119}\.(?:" + "|".join(allowed) + ")", re.I)

KEY = os.environ.get("PORTAL_KEY", "").encode()
if not KEY:
    raise RuntimeError("Set PORTAL_KEY before starting Portal")

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False, description="Server PORTAL_KEY")
notifications = Notifications(configuration(os.getenv("PORTAL_WEBHOOKS", "[]")))
timer: asyncio.TimerHandle | None = None
current: str | None = None
current_revision: int | None = None
live_data: dict[str, Any] | None = None
page_version = 0
displayed_files: set[str] = set()
tabs: dict[str, Session] = {}
revision = time.time_ns() // 1000
changed = asyncio.Event()
history_changed = asyncio.Event()
stopping = False


class PortalServer(uvicorn.Server):
    async def shutdown(self, sockets=None) -> None:
        # Uvicorn waits for HTTP streams to finish before running lifespan shutdown.
        global stopping
        stopping = True
        notifications.close_streams()
        if timer:
            timer.cancel()
        for tab in list(tabs.values()):
            tab.close()
        changed.set()
        history_changed.set()
        await super().shutdown(sockets)


async def verify_api_key(api_key: str | None = Security(api_key_header)) -> None:
    if not api_key or not secrets.compare_digest(api_key.encode(), KEY):
        raise HTTPException(401, "Invalid API key", headers={"WWW-Authenticate": "APIKey"})


def is_local(request: Request) -> bool:
    return (
        request.client is not None
        and request.client.host in {"127.0.0.1", "::1"}
        and request.url.hostname in {"localhost", "127.0.0.1", "::1"}
    )


@app.get("/", include_in_schema=False)
@app.get("/admin", include_in_schema=False)
async def index(request: Request) -> FileResponse:
    page = "admin.html" if request.url.path.endswith("/admin") else "index.html"
    return FileResponse(frontend / page, headers={
        "Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"
    })


def notify_viewers() -> int:
    global changed, revision
    revision += 1
    changed.set()
    changed = asyncio.Event()
    return revision


media = ViewerMedia(notify_viewers)
viewers = media.viewers


@app.post("/viewers/{id}", include_in_schema=False, max_body_size=128 * 1024)
async def update_viewer(id: str, viewer: Registration | Message, request: Request) -> Response:
    tab = tabs.get(id)
    if tab is None:
        raise HTTPException(404, "Viewer disconnected")
    if isinstance(viewer, Message):
        if not viewers[id] or not viewers[id].screen:
            raise HTTPException(403, "Screen disabled")
        state = tab.message(viewer)
        if state is not None:
            return Response(json.dumps(state), media_type="application/json", headers={"Cache-Control": "no-store"})
        return Response(status_code=204)
    if not trusted.is_viewer(request) or not viewer.screen:
        viewer.trusted = False
    if not viewer.trusted:
        viewer.capabilities.trusted = dict.fromkeys(viewer.capabilities.trusted, "disabled")
    previous = viewers[id]
    info = media.report(id, ViewerReport(**viewer.model_dump(exclude={"identity"})), viewer.identity)
    if previous and ((previous.screen and not info.screen) or (previous.trusted and not info.trusted)):
        tab.revoke(screen=info.screen)
    elif info != previous:
        tab.changed()
    headers = {"X-Viewer-Id": info.id}
    if trusted.is_viewer(request):
        headers["X-Portal-Trusted-Origin"] = trusted.TRUSTED
    return Response(status_code=204, headers=headers)


@app.post("/viewers/{id}/media", include_in_schema=False, status_code=204)
async def upload_media(id: str, request: Request) -> Response:
    return await media.upload(id, request)


async def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@app.get(
    "/portal/events", dependencies=[Depends(verify_api_key)], operation_id="get_portal_events",
    response_model=EventPage, responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def get_portal_events(
    request: Request, response: Response, viewer: Target | None = None,
    key: Annotated[list[str] | None, Query(description="Repeat to select top-level state keys.")] = None,
    start_time: Timestamp | None = None, end_time: Timestamp | None = None,
    last_event_id: str | None = None,
    resume: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    target: Annotated[Target | None, Query(include_in_schema=False)] = None,
):
    """Read retained state changes from start_time (inclusive) to end_time (exclusive).
    Request text/event-stream for live SSE with optional replay. Resume with Last-Event-ID.
    """
    if target and viewer and target != viewer:
        raise HTTPException(422, "Conflicting viewer and target")
    if resume and last_event_id and resume != last_event_id:
        raise HTTPException(422, "Conflicting event cursors")
    cursor = resume or last_event_id
    try:
        filters = EventFilter(viewer or target, key or [], start_time, end_time)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    headers = {"Cache-Control": "no-store", "Vary": "Accept"}
    accept = request.headers.get("accept", "").lower()
    if any(item.partition(";")[0].strip() == "text/event-stream"
           and not re.search(r";\s*q=0(?:\.0*)?\s*(?:;|$)", item) for item in accept.split(",")):
        return EventSourceResponse(notifications.follow(filters, cursor),
                                   headers={**headers, "X-Accel-Buffering": "no"})
    response.headers.update(headers)
    return notifications.read(filters, cursor)


async def agent_subscription(
    agent: bool = False, viewer: bool = False, target: Target | None = None,
    key: Annotated[list[str] | None, Query()] = None,
    last_event_id: Annotated[str | None, Header()] = None,
    api_key: str | None = Security(api_key_header),
):
    # Check credentials before the streaming response commits a 200 status.
    if agent:
        await verify_api_key(api_key)
        if viewer:
            raise HTTPException(400, "Choose an agent or viewer subscription")
        return notifications.subscribe(target, key or [], last_event_id)
    if target or key:
        raise HTTPException(400, "Filters require agent=true")


@app.get("/events", include_in_schema=False, response_class=EventSourceResponse, dependencies=[Depends(no_store)])
async def events(
    viewer: bool = False,
    subscription: Annotated[AsyncIterator[ServerSentEvent] | None, Depends(agent_subscription)] = None,
) -> AsyncIterator[ServerSentEvent]:
    if subscription is not None:
        async for event in subscription:
            yield event
        return
    client = secrets.token_urlsafe(16)
    tab = None
    if viewer:
        viewers[client] = None
        tab = tabs[client] = Session(client, notify_viewers, Layer(current, live_data),
                                     lambda *args: notifications.publish(viewers.get(client), *args))
    seen = -1
    media_token = None
    try:
        while not stopping:
            event = changed
            if tab:
                for update in tab.events():
                    yield update
                media_token, update = media.event(client, media_token)
                if update:
                    yield update
            elif seen != page_version:
                seen = page_version
                yield ServerSentEvent(raw_data=json.dumps(current))
            await event.wait()
    finally:
        if tab:
            tabs.pop(client, None)
            tab.close()
            media.disconnect(client)


@app.get("/proxy", include_in_schema=False)
def proxy(url: str) -> Response:
    headers = {"Access-Control-Allow-Origin": "*", "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    try:
        target = urlsplit(url)
        host = target.hostname
        if target.scheme != "https" or not host or target.username is not None or target.port not in (None, 443):
            raise HTTPException(403, "Expected a public HTTPS URL on port 443", headers=headers)
        if "*" not in proxy_hosts and host not in proxy_hosts:
            raise HTTPException(403, "Host not allowed", headers=headers)

        # Connect to the checked IP, keeping the original hostname for TLS and Host.
        addresses = [ip_address(a[4][0]) for a in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
        if not addresses or any(not ip.is_global or ip.is_multicast or ip.is_reserved for ip in addresses):
            raise HTTPException(403, "Public addresses only", headers=headers)

        path = (target.path or "/") + ("?" + target.query if target.query else "")
        with urllib3.HTTPSConnectionPool(str(addresses[0]), server_hostname=host, timeout=5) as pool:
            with pool.request(
                "GET", path, headers={"Host": target.netloc, **proxy_headers.get(host, {})},
                redirect=False, retries=False, preload_content=False,
            ) as upstream:
                if 300 <= upstream.status < 400:
                    raise HTTPException(502, "Upstream redirects are disabled", headers=headers)
                body = upstream.read(MAX_PROXY_BYTES + 1)
                if len(body) > MAX_PROXY_BYTES:
                    raise HTTPException(502, "Upstream response too large", headers=headers)
                content_type = upstream.headers.get("Content-Type", "").partition(";")[0].lower()
                media = "application/json" if content_type == "application/json" else "text/plain"
                return Response(body, status_code=upstream.status, media_type=media, headers=headers)
    except (TimeoutError, urllib3.exceptions.TimeoutError):
        raise HTTPException(504, "Upstream timed out", headers=headers)
    except (OSError, urllib3.exceptions.HTTPError):
        raise HTTPException(502, "Upstream request failed", headers=headers)
    except ValueError:
        raise HTTPException(400, "Invalid URL", headers=headers)


HTML = Annotated[str, Field(pattern=r"\S", description="Non-blank HTML rendered in a sandbox.")]


class ScreenContent(BaseModel, extra="forbid"):
    """Show HTML until replaced or expired, or clear the screen."""

    content: HTML | None = Field(description="HTML to show, or null to clear the targeted layer.")
    duration: float | None = Field(
        default=None, gt=0, strict=True, allow_inf_nan=False,
        description="Seconds until expiry. Omit to keep a screen until replaced. Overlays default to 10 seconds."
    )

    @model_validator(mode="before")
    @classmethod
    def accept_html(cls, data: object) -> object:
        if isinstance(data, bytes):
            try:
                return {"content": data.decode()}
            except UnicodeDecodeError:
                raise HTTPException(400, "Expected UTF-8 HTML")
        return data

    @model_validator(mode="after")
    def validate_duration(self) -> "ScreenContent":
        if self.content is None and self.duration is not None:
            raise ValueError("Omit duration when clearing")
        return self


class PortalRequest(ScreenContent):
    """Send HTML to a screen or an independent overlay."""

    duration: float | None = Field(None, ge=0, strict=True, allow_inf_nan=False,
                                   description="Seconds. Overlays default to 10, zero keeps an overlay active.")
    viewer: Target | None = None
    overlay: bool = Field(False, strict=True)
    overlay_id: OverlayId | None = Field(None, description="Name to create, replace or clear with overlay=true.")
    id: OverlayId | None = Field(None, json_schema_extra={"deprecated": True}, description="Legacy alias for overlay_id.")
    wait: bool = Field(False, strict=True, description="Wait for portal.resolve(value) or portal.reject(message).")
    timeout: float = Field(30, gt=0, le=120, strict=True, allow_inf_nan=False)
    trusted: bool = Field(False, strict=True, description="Request native APIs on a dedicated origin. Requires viewer opt-in and an explicit target.")

    @model_validator(mode="after")
    def check_layer(self):
        if self.id is not None:
            if self.overlay_id is not None and self.overlay_id != self.id:
                raise ValueError("Conflicting overlay_id and id")
            self.overlay_id = self.id
        if not self.overlay and (self.overlay_id is not None or self.duration == 0):
            raise ValueError("overlay_id and duration zero require overlay=true")
        if self.content is None and self.wait:
            raise ValueError("Cannot wait while clearing")
        if self.trusted and (not self.viewer or self.content is None):
            raise ValueError("Trusted applications require a viewer and content")
        return self


ScreenTitle = Annotated[str, Field(pattern=r"\S", max_length=120, description="Name in the saved screens list.")]


class SavedScreen(ScreenContent):
    """HTML saved in history without changing the live screen."""
    content: HTML
    title: ScreenTitle | None = Field(default=None, description="Saved name. Defaults to the HTML title or heading.")


class RenameRequest(BaseModel, extra="forbid"):
    title: ScreenTitle


class HistoryEntry(BaseModel):
    id: int = Field(description="Revision ID for retrieving the full HTML.")
    created_at: datetime = Field(description="When the screen was posted, in UTC.")
    preview: str = Field(description="First 120 characters of the HTML.")
    title: str | None = Field(description="Saved name, or a title derived from the HTML when available.")
    live: bool = Field(default=False, description="Whether this revision is on screen.")


def history_entry(revision: int, created_at: float, data: SavedScreen) -> HistoryEntry:
    content = data.content
    match = re.search(r"<title\b[^>]*>([^<]+)", content, re.I) or re.search(r"<h1\b[^>]*>([^<]+)", content, re.I)
    title = unescape(match[1] if match else content.partition("<")[0]).strip()[:120]
    return HistoryEntry(id=revision, created_at=created_at, preview=content[:120], title=data.title or title or None)


RevisionId = Annotated[int, PathParam(gt=0, description="Revision ID returned by list_portal_history.")]
history: dict[int, HistoryEntry] = {}
session: dict[int, SavedScreen] = {}


def read_revision(revision: int) -> SavedScreen:
    if revision not in history:
        raise HTTPException(404, "Revision not found")
    if not persist:
        return session[revision]
    path = history_dir / f"{revision}.json"
    if path.is_symlink() or not path.is_file():
        raise HTTPException(404, "Revision not found")
    try:
        return SavedScreen.model_validate_json(path.read_bytes())
    except (OSError, ValidationError):
        raise HTTPException(500, "Could not read revision")


class PortalState(BaseModel):
    content: str | None = Field(description="HTML currently on screen, or null when idle.")
    data: dict[str, Any] | None = Field(description="Latest JSON object for this page, or null before its first update.")
    revision: int = Field(description="Pass as since to wait for changes in the same scope.")
    viewers: list[Viewer] = Field(description="Connected viewers, capabilities, active overlay IDs and state.")


class Success(BaseModel):
    ok: bool = Field(description="True when the server accepted the request.")


class ApplicationResult(BaseModel):
    ok: bool | None = None
    result: Any = None


@app.get("/portal", dependencies=[Depends(verify_api_key)], operation_id="get_portal")
async def get_portal(response: Response, request: Request, viewer: Target | None = None,
                     include: Literal["capabilities"] | None = None,
                     since: Annotated[int | None, Field(ge=0)] = None,
                     timeout: Annotated[float, Field(ge=0, le=60, allow_inf_nan=False)] = 30) -> PortalState:
    """Read screens and viewer state. Target a viewer by ID or name. Use include=capabilities for full
    status or since=revision to wait for changes."""
    response.headers["Cache-Control"] = "no-store"
    target = tabs[media.target(viewer)] if viewer else None
    deadline = time.monotonic() + timeout
    while True:
        if target and target.client not in tabs:
            raise HTTPException(404, "Viewer disconnected")
        version = target.revision if target else revision
        remaining = deadline - time.monotonic()
        if since != version or remaining <= 0 or stopping:
            break
        wake = changed
        if await request.is_disconnected():
            raise HTTPException(499, "Caller disconnected")
        try:
            await asyncio.wait_for(wake.wait(), min(remaining, 1))
        except TimeoutError:
            pass
    screen = target.layers.get(None) if target else None
    return PortalState(content=screen.content if screen else current, data=screen.data if screen else live_data,
                       revision=version, viewers=[tabs[k].describe(v, detailed=include == "capabilities") for k, v in viewers.items()
                                                  if v and (not target or k == target.client)])


@app.post(
    "/portal/media", dependencies=[Depends(verify_api_key)], operation_id="get_portal_media",
    response_class=Response, max_body_size=1024,
    responses={200: {"content": {mime: {"schema": {"type": "string", "format": "binary"}}
                                 for formats in FORMATS.values() for mime in formats}}},
)
async def get_portal_media(data: MediaRequest, request: Request) -> Response:
    """Activate a viewer's enabled camera or microphone and return fresh media. Omit viewer only when unambiguous."""
    body, mime = await media.capture(data, request)
    return Response(body, media_type=mime, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@app.post(
    "/portal/data", dependencies=[Depends(verify_api_key)], operation_id="set_portal_data",
    max_body_size=MAX_HTML_MB * 1_000_000,
    description="Replace portal.data and trigger portal.ondata without reloading. Use overlay_id for overlays.",
)
async def set_portal_data(data: Annotated[dict[str, Any], Body(
    description="Complete JSON object. Use viewer and overlay_id query parameters for routing.", examples=[{"temperature": 24}]
)], viewer: Target | None = None, overlay_id: OverlayId | Literal[""] | None = None) -> Success:
    global live_data
    targets = [tabs[media.target(viewer)]] if viewer else list(tabs.values())
    layers = [(t, t.layers.get(overlay_id)) for t in targets]
    broadcast = not viewer and overlay_id is None
    if broadcast and current is not None:
        live_data = data
    elif not any(layer and layer.content is not None for _, layer in layers):
        raise HTTPException(409, "Set matching content before sending data")
    for tab, layer in layers:
        if layer and layer.content is not None:
            layer.data = data
            layer.data_version += 1
            tab.changed()
    notify_viewers()
    return Success(ok=True)


@app.get("/portal/history", dependencies=[Depends(verify_api_key), Depends(no_store)], operation_id="list_portal_history")
async def list_portal_history() -> list[HistoryEntry]:
    """List recent screens newest first. Use a revision ID to read the full HTML."""
    return [history[key].model_copy(update={"live": key == current_revision}) for key in sorted(history, reverse=True)]


@app.get("/portal/history/events", response_class=EventSourceResponse, include_in_schema=False,
         dependencies=[Depends(verify_api_key), Depends(no_store)])
async def history_events() -> AsyncIterator[list[HistoryEntry]]:
    """Send the current list on connect and whenever history or the live selection changes."""
    while not stopping:
        event = history_changed
        yield await list_portal_history()
        await event.wait()


def notify_history() -> None:
    global history_changed
    history_changed.set()
    history_changed = asyncio.Event()


def write_revision(revision: int, data: SavedScreen, created_at: float) -> None:
    if persist:
        with tempfile.TemporaryDirectory(dir=history_dir) as folder:
            temp = Path(folder) / "revision"
            temp.touch(mode=0o600)
            temp.write_text(data.model_dump_json(exclude_none=True), encoding="utf-8")
            os.utime(temp, (created_at, created_at))
            temp.replace(history_dir / f"{revision}.json")
    else:
        session[revision] = data
    history[revision] = history_entry(revision, created_at, data)
    notify_history()


def save_revision(data: SavedScreen, *, publish: bool) -> HistoryEntry:
    # Saving a draft must not evict the live screen or lose it on restart.
    if not publish and PORTAL_HISTORY_LIMIT == 1 and current_revision in history:
        raise HTTPException(409, "History needs room for both the live screen and a saved version")
    revision = max(time.time_ns() // 1000, max(history, default=0) + 1)
    write_revision(revision, data, time.time())
    while len(history) > PORTAL_HISTORY_LIMIT:
        remove_revision(min(key for key in history if publish or key != current_revision))
    return history[revision]


@app.post("/portal/history", dependencies=[Depends(verify_api_key)], operation_id="save_portal_revision",
          status_code=201, max_body_size=MAX_HTML_MB * 1_000_000)
async def save_portal_revision(data: SavedScreen) -> HistoryEntry:
    """Save a new version without changing the live screen. Call show_portal_revision with its ID to put it live."""
    return save_revision(data, publish=False)


@app.patch("/portal/history/{id}", dependencies=[Depends(verify_api_key)], operation_id="rename_portal_revision")
async def rename_portal_revision(id: RevisionId, data: RenameRequest) -> Success:
    """Rename a saved screen without changing the HTML, timer, live data or history order."""
    saved = read_revision(id).model_copy(update={"title": data.title.strip()})
    write_revision(id, saved, history[id].created_at.timestamp())
    return Success(ok=True)


@app.get("/portal/history/{id}", dependencies=[Depends(verify_api_key)], operation_id="get_portal_revision")
async def get_portal_revision(id: RevisionId, response: Response) -> ScreenContent:
    """Read a previous screen and its original duration. Edit and submit it to set_portal to create a new revision."""
    response.headers["Cache-Control"] = "no-store"
    return read_revision(id)


@app.post("/portal/history/{id}", dependencies=[Depends(verify_api_key)], operation_id="show_portal_revision")
async def show_portal_revision(id: RevisionId) -> Success:
    """Show a saved screen without duplicating it. Restart its original timer and reset live data."""
    activate(id, read_revision(id))
    return Success(ok=True)


def remove_revision(revision: int) -> None:
    if persist:
        (history_dir / f"{revision}.json").unlink(missing_ok=True)
    else:
        del session[revision]
    del history[revision]
    notify_history()


@app.delete("/portal/history/{id}", dependencies=[Depends(verify_api_key)], operation_id="delete_portal_revision")
async def delete_portal_revision(id: RevisionId) -> Success:
    """Permanently delete one revision. If it is live, it stays visible but will not return on restart."""
    if id not in history:
        raise HTTPException(404, "Revision not found")
    if persist and active_file.is_file() and not active_file.is_symlink() and active_file.read_text() == str(id):
        active_file.unlink()
    remove_revision(id)
    return Success(ok=True)


@app.delete("/portal/history", dependencies=[Depends(verify_api_key)], operation_id="clear_portal_history")
async def clear_portal_history() -> Success:
    """Permanently delete all revisions. Keep the live screen and uploads. The next startup will be idle."""
    if persist:
        active_file.unlink(missing_ok=True)
        for path in history_dir.glob("*.json"):
            if re.fullmatch(r"[1-9][0-9]*", path.stem) and path.is_file() and not path.is_symlink():
                path.unlink()
    history.clear()
    session.clear()
    notify_history()
    return Success(ok=True)


@app.post(
    "/portal",
    operation_id="set_portal", response_model_exclude_unset=True,
    dependencies=[Depends(verify_api_key)],
    max_body_size=MAX_HTML_MB * 1_000_000,
    description=(
        "Show sandboxed HTML or clear with null. Target a viewer by ID or name, or broadcast. "
        "Use overlay=true for a click-through overlay, optionally named with overlay_id. "
        "Use wait=true for one viewer's result. Trusted mode requires viewer opt-in."
    ),
    openapi_extra={"requestBody": {"content": {
        "text/html": {"schema": {"type": "string"}, "example": "<h1>Hello</h1>"}
    }}},
)
async def set_portal(request: Request, data: Annotated[PortalRequest, Body(openapi_examples={
    "single": {"summary": "Show HTML", "value": {"content": "<h1>Hello</h1>"}},
    "timed": {"summary": "Show for 10 seconds", "value": {"content": "<h1>Ready</h1>", "duration": 10}},
    "overlay": {"summary": "Show a temporary reminder", "value": {
        "overlay": True, "overlay_id": "reminder", "duration": 10,
        "content": "<div style='position:fixed;bottom:5%;right:3%;padding:1em;background:#222;color:white'>Meeting in 5 minutes</div>"
    }},
    "dismiss": {"summary": "Dismiss the overlay", "value": {"overlay": True, "overlay_id": "reminder", "content": None}},
})]) -> ApplicationResult:
    if data.viewer or data.overlay or data.wait:
        targets = [tabs[media.target(data.viewer)]] if data.viewer or data.wait else list(tabs.values())
        key = (data.overlay_id or "") if data.overlay else None
        if data.trusted and (not trusted.TRUSTED or not viewers[targets[0].client].trusted):
            raise HTTPException(403, "Trusted mode disabled")
        if data.content is not None:
            if any(key not in t.layers and len(t.layers) - 1 >= MAX_OVERLAYS for t in targets):
                raise HTTPException(409, "Too many overlays")
            if (data.viewer or data.wait) and not viewers[targets[0].client].screen:
                raise HTTPException(403, "Screen disabled")
        duration = data.duration
        if data.overlay and duration is None:
            duration = 0 if data.wait else 10
        files_used = linked_files(data.content)
        for tab in targets:
            if data.content is not None and viewers[tab.client] and not viewers[tab.client].screen:
                continue
            layer = Layer(data.content, trusted=data.trusted, files=files_used, targeted=True)
            if data.wait:
                layer.result = asyncio.get_running_loop().create_future()
            tab.replace(key, layer, duration)
            if data.wait:
                return ApplicationResult(result=await tab.wait(key, layer, data.timeout, request))
        return ApplicationResult(ok=True)
    revision = None
    if data.content is not None:
        revision = save_revision(SavedScreen(content=data.content, duration=data.duration), publish=True).id
    activate(revision, data)
    return ApplicationResult(ok=True)


def linked_files(content: str | None) -> set[str]:
    return {unquote(path) for path in re.findall(r"""/files/([^/?"'`#<>()\r\n]+)""", content or "")}


def activate(revision: int | None, data: ScreenContent) -> None:
    if persist and revision is not None:
        # The pointer's timestamp starts the timer, even for an older revision.
        with tempfile.TemporaryDirectory(dir=history_dir) as folder:
            temp = Path(folder) / "current"
            temp.write_text(str(revision))
            temp.replace(active_file)
    show(data.content, time.time() + data.duration if data.duration else None, revision)


def show(content: str | None, expires_at: float | None = None, revision: int | None = None, *, expiry: bool = False) -> None:
    global current, current_revision, displayed_files, live_data, page_version, timer
    if timer:
        timer.cancel()
        timer = None
    if expires_at is not None:
        remaining = expires_at - time.time()
        if remaining > 0:
            timer = asyncio.get_running_loop().call_later(remaining, lambda: show(None, expiry=True))
        else:
            content = None

    current = content
    current_revision = revision if content is not None else None
    live_data = None
    page_version += 1
    for tab in tabs.values():
        if not expiry or not tab.layers[None].targeted:
            tab.replace(None, Layer(content))
    displayed_files = linked_files(current)
    notify_viewers()
    notify_history()
    if persist and content is None:
        active_file.unlink(missing_ok=True)


class FileInfo(BaseModel):
    name: str = Field(description="Stored filename, including extension.")
    size: int = Field(ge=0, description="File size in bytes.")
    url: str = Field(description="Relative URL to use in displayed HTML.", examples=["/files/clip.mp4"])


def file_path(name: str, *, existing: bool = True) -> Path:
    path = files / name
    if not filename.fullmatch(name) or len(name.encode()) > 255 or path.is_symlink():
        raise HTTPException(400, "Invalid media filename")
    if existing and not path.is_file():
        raise HTTPException(404, "File not found")
    return path


def describe(path: Path) -> FileInfo:
    return FileInfo(name=path.name, size=path.stat().st_size, url=f"/files/{quote(path.name)}")


@app.get("/files", dependencies=[Depends(verify_api_key)], operation_id="list_files")
def list_files() -> list[FileInfo]:
    """List stored media and the URLs available to the live screen."""
    return [describe(p) for p in sorted(files.iterdir())
            if filename.fullmatch(p.name) and not p.is_symlink() and p.is_file()]


Filename = Annotated[str, PathParam(description="Stored filename returned by POST /files.", examples=["clip.mp4"])]


@app.get(
    "/files/{name}", operation_id="download_file", response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}},
)
async def download_file(name: Filename, request: Request, api_key: str | None = Security(api_key_header)) -> FileResponse:
    """Remote viewers can read media linked in the current HTML. Other downloads require the API key."""
    if not is_local(request) and name not in displayed_files and not any(
        name in layer.files for tab in tabs.values() for layer in tab.layers.values()
    ):
        await verify_api_key(api_key)
    return FileResponse(file_path(name), headers={"Cache-Control": "no-store"})


class FileUpload(BaseModel):
    file: UploadFile = Field(description=f"Media file up to {MAX_UPLOAD_MIB} MiB. Extensions: {extensions}.")


# Keep multipart parsing after API key validation.
upload_schema = {"requestBody": {"required": True, "content": {
    "multipart/form-data": {"schema": FileUpload.model_json_schema()}
}}}


async def uploaded_file(
    request: Request, content_length: Annotated[int | None, Header(include_in_schema=False)] = None
) -> AsyncIterator[UploadFile]:
    if content_length is None:
        raise HTTPException(411, "Content-Length required")
    if content_length > MAX_UPLOAD + 65536:
        raise HTTPException(413, f"Maximum upload size is {MAX_UPLOAD_MIB} MiB")
    async with request.form(max_files=1, max_fields=0) as form:
        try:
            file = FileUpload.model_validate(form).file
        except ValidationError:
            raise HTTPException(422, "Expected a file field")
        if file.size is None or file.size > MAX_UPLOAD:
            raise HTTPException(413, f"Maximum upload size is {MAX_UPLOAD_MIB} MiB")
        yield file


def save_file(file: UploadFile, name: str, *, replace: bool) -> FileInfo:
    path = file_path(name, existing=replace)
    extension = path.suffix.lower().lstrip(".").replace("jpeg", "jpg")
    if filetype.guess_extension(file.file.read(8192)) != extension:
        raise HTTPException(415, "File contents do not match the extension")

    file.file.seek(0)
    with tempfile.TemporaryDirectory(dir=files) as folder:
        temp = Path(folder) / name
        with temp.open("wb") as output:
            shutil.copyfileobj(file.file, output)
        if replace:
            temp.replace(file_path(name))
        else:
            try:
                os.link(temp, path)
            except FileExistsError:
                raise HTTPException(409, "File exists. Use PUT to replace it")
    return describe(path)


@app.post("/files", status_code=201, operation_id="create_file",
          dependencies=[Depends(verify_api_key)], openapi_extra=upload_schema)
def create_file(file: Annotated[UploadFile, Depends(uploaded_file)]) -> FileInfo:
    """Store a file without changing the screen. Duplicate names return 409."""
    return save_file(file, file.filename or "", replace=False)


@app.put("/files/{name}", operation_id="replace_file",
         dependencies=[Depends(verify_api_key)], openapi_extra=upload_schema)
def replace_file(name: Filename, file: Annotated[UploadFile, Depends(uploaded_file)]) -> FileInfo:
    """Replace an existing file at the same URL without changing the screen."""
    return save_file(file, name, replace=True)


@app.delete("/files/{name}", dependencies=[Depends(verify_api_key)], operation_id="delete_file")
def delete_file(name: Filename) -> Success:
    """Delete a stored file. This does not clear the live screen."""
    file_path(name).unlink()
    return Success(ok=True)


# FastAPI strips null values from OpenAPI examples during schema generation.
examples = app.openapi()["paths"]["/portal"]["post"]["requestBody"]["content"]["application/json"]["examples"]
examples["clear"] = {"summary": "Clear the screen", "value": {"content": None}}
