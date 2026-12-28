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
from typing import Annotated, Any
from urllib.parse import quote, unquote, urlsplit

import filetype
import urllib3
import uvicorn
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request, Response, Security, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError, model_validator

from .media import FORMATS, MediaRequest, Viewer, ViewerMedia, ViewerReport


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
    try:
        yield
    finally:
        if timer:
            timer.cancel()
        if overlay_timer:
            overlay_timer.cancel()


app = FastAPI(title="Portal", redoc_url=None, lifespan=lifespan)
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

extensions = os.getenv("ALLOWED_EXTENSIONS", "mp4,png,jpg,jpeg,gif,webp")
allowed = {ext.strip().lower().lstrip(".") for ext in extensions.split(",")}
if not all(re.fullmatch(r"[a-z0-9]+", ext) for ext in allowed):
    raise RuntimeError("ALLOWED_EXTENSIONS must be a comma-separated list of file extensions")
filename = re.compile(r"[\w-][\w .-]{0,119}\.(?:" + "|".join(allowed) + ")", re.I)

KEY = os.environ.get("PORTAL_KEY", "").encode()
if not KEY:
    raise RuntimeError("Set PORTAL_KEY before starting Portal")

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False, description="Server PORTAL_KEY")
timer: asyncio.TimerHandle | None = None
current: str | None = None
current_revision: int | None = None
live_data: dict[str, Any] | None = None
page_version = 0
data_version = 0
displayed_files: set[str] = set()
overlay_files: set[str] = set()
overlay_timer: asyncio.TimerHandle | None = None
pending_overlays: dict[str, ServerSentEvent] = {}
changed = asyncio.Event()
history_changed = asyncio.Event()
stopping = False


class PortalServer(uvicorn.Server):
    async def shutdown(self, sockets=None) -> None:
        # Uvicorn waits for HTTP streams to finish before running lifespan shutdown.
        global stopping
        stopping = True
        if timer:
            timer.cancel()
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


def notify_viewers() -> None:
    global changed
    changed.set()
    changed = asyncio.Event()


media = ViewerMedia(notify_viewers)
viewers = media.viewers


@app.post("/viewers/{id}", include_in_schema=False, status_code=204, max_body_size=1024)
async def update_viewer(id: str, viewer: ViewerReport) -> Response:
    media.report(id, viewer)
    return Response(status_code=204)


@app.post("/viewers/{id}/media", include_in_schema=False, status_code=204)
async def upload_media(id: str, request: Request) -> Response:
    return await media.upload(id, request)


async def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@app.get("/events", include_in_schema=False, response_class=EventSourceResponse, dependencies=[Depends(no_store)])
async def events(viewer: bool = False) -> AsyncIterator[ServerSentEvent]:
    client = secrets.token_urlsafe(16)
    if viewer:
        viewers[client] = None
    seen = seen_data = -1
    media_token = None
    try:
        while not stopping:
            event = changed
            if seen != page_version:
                seen = page_version
                seen_data = data_version
                if viewer:
                    yield ServerSentEvent(id=client, data={"content": current, "data": live_data})
                else:
                    yield ServerSentEvent(raw_data=json.dumps(current))
            elif viewer and seen_data != data_version:
                seen_data = data_version
                yield ServerSentEvent(event="data", data=live_data)
            if client in pending_overlays:
                yield pending_overlays.pop(client)
            if viewer:
                media_token, update = media.event(client, media_token)
                if update:
                    yield update
            await event.wait()
    finally:
        media.disconnect(client)
        pending_overlays.pop(client, None)
        if not viewers and overlay_timer:
            send_overlay(None)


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
    """Replace the screen or send a temporary overlay to connected viewers."""

    overlay: bool = Field(
        default=False, strict=True,
        description="Show over the running screen without saving or replaying. Set content to null to dismiss only the overlay."
    )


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
    viewers: list[Viewer] = Field(description="Connected browser viewports. Empty when no viewers are connected.")


class Success(BaseModel):
    ok: bool = Field(description="True when the server accepted the request.")


@app.get("/portal", dependencies=[Depends(verify_api_key)], operation_id="get_portal")
async def get_portal(response: Response) -> PortalState:
    """Read HTML, latest data and connected viewers. Use viewer IDs, names and enabled inputs for get_portal_media."""
    response.headers["Cache-Control"] = "no-store"
    return PortalState(content=current, data=live_data, viewers=[v for v in viewers.values() if v is not None])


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


proxy_hint = "The live data proxy is disabled."
if proxy_hosts:
    proxy_hint = (
        "If CORS blocks a public HTTPS feed, use fetch('/proxy?url=' + encodeURIComponent(url)) "
        "in the HTML. Keep credentials out of the page."
    )
    if "*" not in proxy_hosts:
        proxy_hint += f" Allowed hosts: {', '.join(sorted(proxy_hosts))}."


@app.post(
    "/portal/data", dependencies=[Depends(verify_api_key)], operation_id="set_portal_data",
    max_body_size=MAX_HTML_MB * 1_000_000,
    description=(
        "Push agent-provided data to the current page. For a public feed, prefer fetch(url) in the HTML. "
        f"{proxy_hint} "
        "First call set_portal with HTML that defines portal.ondata = data => render(data). "
        "Each call replaces portal.data and runs the callback without reloading or resetting the timer. "
        "New viewers receive the latest object. It resets to null on page replacement, clear or server restart."
    ),
)
async def set_portal_data(data: Annotated[dict[str, Any], Body(
    description="Complete JSON object for the current page.", examples=[{"temperature": 24}]
)]) -> Success:
    global live_data, data_version
    if current is None:
        raise HTTPException(409, "Set screen content before sending data")
    live_data = data
    data_version += 1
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
    operation_id="set_portal",
    dependencies=[Depends(verify_api_key)],
    max_body_size=MAX_HTML_MB * 1_000_000,
    description=(
        "Replace the screen with HTML. Set duration in seconds to clear it automatically. "
        "Set overlay=true to send temporary HTML in a transparent, click-through layer to connected viewers only. "
        "It replaces any previous overlay, expires after duration (default 10 seconds), and is never saved or replayed. "
        "Use overlay=true with null content to dismiss it. The underlying page, timer and data are unchanged. "
        "Send null as content to clear. Check get_portal for viewer sizes. "
        f"Prefer direct URLs or fetch(url) in the page so it updates independently. {proxy_hint} "
        "Only use set_portal_data for agent-pushed updates. In the HTML, assign portal.ondata = data => render(data) "
        "to receive the latest object and future updates. Read portal.data at any time, initially null. "
        f"Replacing HTML resets data. Raw text/html stays until replaced. Maximum request size: {MAX_HTML_MB} MB."
    ),
    openapi_extra={"requestBody": {"content": {
        "text/html": {"schema": {"type": "string"}, "example": "<h1>Hello</h1>"}
    }}},
)
async def set_portal(data: Annotated[PortalRequest, Body(openapi_examples={
    "single": {"summary": "Show HTML", "value": {"content": "<h1>Hello</h1>"}},
    "timed": {"summary": "Show for 10 seconds", "value": {"content": "<h1>Ready</h1>", "duration": 10}},
    "overlay": {"summary": "Show a temporary reminder", "value": {
        "overlay": True, "duration": 10,
        "content": "<div style='position:fixed;bottom:5%;right:3%;padding:1em;background:#222;color:white'>Meeting in 5 minutes</div>"
    }},
    "dismiss": {"summary": "Dismiss the overlay", "value": {"overlay": True, "content": None}},
})]) -> Success:
    if data.overlay:
        send_overlay(data.content, data.duration)
        return Success(ok=True)
    revision = None
    if data.content is not None:
        revision = save_revision(SavedScreen(content=data.content, duration=data.duration), publish=True).id
    activate(revision, data)
    return Success(ok=True)


def linked_files(content: str | None) -> set[str]:
    return {unquote(path) for path in re.findall(r"""/files/([^/?"'`#<>()\r\n]+)""", content or "")}


def send_overlay(content: str | None, duration: float | None = None) -> None:
    global overlay_timer
    if overlay_timer:
        overlay_timer.cancel()
        overlay_timer = None
    overlay_files.clear()
    if not viewers:
        return

    # Only current connections get the event. Each drops its copy on delivery.
    if content is not None:
        duration = duration or 10
        overlay_files.update(linked_files(content))
        overlay_timer = asyncio.get_running_loop().call_later(duration, send_overlay, None)
    event = ServerSentEvent(event="overlay", data={"content": content, "duration": duration})
    pending_overlays.update(dict.fromkeys(viewers, event))
    notify_viewers()


def activate(revision: int | None, data: ScreenContent) -> None:
    if persist and revision is not None:
        # The pointer's timestamp starts the timer, even for an older revision.
        with tempfile.TemporaryDirectory(dir=history_dir) as folder:
            temp = Path(folder) / "current"
            temp.write_text(str(revision))
            temp.replace(active_file)
    show(data.content, time.time() + data.duration if data.duration else None, revision)


def show(content: str | None, expires_at: float | None = None, revision: int | None = None) -> None:
    global current, current_revision, displayed_files, live_data, page_version, timer
    if timer:
        timer.cancel()
        timer = None
    if expires_at is not None:
        remaining = expires_at - time.time()
        if remaining > 0:
            timer = asyncio.get_running_loop().call_later(remaining, show, None)
        else:
            content = None

    current = content
    current_revision = revision if content is not None else None
    live_data = None
    page_version += 1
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
    if not is_local(request) and name not in displayed_files and name not in overlay_files:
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
