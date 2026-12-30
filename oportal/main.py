import asyncio
import io
import json
import logging
import os
import re
import secrets
import shutil
import socket
import sys
import tempfile
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime
from ipaddress import ip_address
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import quote, urlsplit

import click
import filetype
import segno
import urllib3
import uvicorn
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Request, Response, Security, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, TypeAdapter, ValidationError, model_validator
from pydantic.json_schema import SkipJsonSchema
from sqlalchemy.exc import SQLAlchemyError

from . import access, images, trusted
from .access import Caller, Grant, header as api_key_header, verify_admin, verify_api_key
from .env import DATA_DIR as files, PERSIST as persist
from .events import store_events
from .internal import db as database
from .compat import OldPaths
from .media import FORMATS, MediaRequest, DeviceMedia
from .models.stores import Attachment, Attachments, StoreOperation, Stores
from .notifications import EventFilter, EventPage, Notifications, Timestamp, configuration
from .screens import Display, HistoryEntry, RenameRequest, SavedScreen, ScreenContent, linked_files
from .routers.stores import (
    admin as stores_admin, attached_store, attachments, database_error, router as stores_router,
)
from .utils import Success, no_store
from .viewer import (
    MAX_OVERLAYS, MAX_STATE, Layer, Message, OverlayId, Registration, ScreenDevice, Session, TagTarget, Target, Device, BrowserReport, DEVICE, merge_patch, same,
)


@asynccontextmanager
async def lifespan(_app: object) -> AsyncIterator[None]:
    await database.run_migrations()
    await Stores.load()
    broadcast.restore()
    if persist:
        for folder in history_dir.iterdir():
            if re.fullmatch(r"[0-9a-f]{24}", folder.name) and folder.is_dir() and not folder.is_symlink():
                display = Display(folder, folder.name)
                display.restore()
                if display.selection.inherit and broadcast.content is None and display.selection.state is not None:
                    display.select(inherit=True)
                displays[folder.name] = display
    for display in [broadcast, *displays.values()]:
        schedule(display)
    if access.REQUIRED:
        for record in access.devices.values():
            rename(record)
    for display in displays.values():
        if owner := display.selection.owner:
            key = access.keys.get(owner)
            if not key or access.expired(key) or display.device not in key.devices:
                display.select()
    notifications.start()
    maintenance = asyncio.create_task(expire_access())
    try:
        yield
    finally:
        maintenance.cancel()
        with suppress(asyncio.CancelledError):
            await maintenance
        await notifications.stop()
        await screens.stop()
        await database.async_engine.dispose()
        for display in [broadcast, *displays.values()]:
            if display.timer:
                display.timer.cancel()
        for tab in list(tabs.values()):
            tab.close()


app = FastAPI(title="Portal", redoc_url=None, lifespan=lifespan)
app.add_middleware(trusted.OriginIsolation)
app.add_middleware(OldPaths)
app.add_exception_handler(SQLAlchemyError, database_error)
frontend = Path(__file__).with_name("build")
app.mount("/_app", StaticFiles(directory=frontend / "_app", check_dir=False))
app.mount("/pwa", StaticFiles(directory=frontend / "pwa", check_dir=False))
history_dir = files / "history"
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

notifications = Notifications(configuration(os.getenv("PORTAL_WEBHOOKS", "[]")))
broadcast = Display(history_dir if persist else None)
displays: dict[str, Display] = {}
page_version = 0
tabs: dict[str, Session] = {}
revision = time.time_ns() // 1000
changed = asyncio.Event()
history_changed = asyncio.Event()
stopping = False


def network_host(host: str) -> str | None:
    if host == "0.0.0.0":
        # Ask the OS for the outgoing interface without sending a packet.
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
                route.connect(("192.0.2.1", 9))
                host = route.getsockname()[0]
        except OSError:
            return None
    address = ip_address(host)
    if address.is_loopback or address.is_link_local or address.is_unspecified:
        return None
    return f"[{host}]" if address.version == 6 else host


def show_network_url(url: str) -> None:
    logging.getLogger("uvicorn.error").info("Network: %s", url)
    if not sys.stderr.isatty():
        return
    qr = segno.make_qr(url)
    if qr.symbol_size()[0] > shutil.get_terminal_size().columns:
        return
    output = io.StringIO()
    qr.terminal(out=output, compact=True)
    click.secho(output.getvalue(), fg="bright_white", bg="black", nl=False, err=True)


class PortalServer(uvicorn.Server):
    async def startup(self, sockets=None) -> None:
        await super().startup(sockets)
        for server in self.servers:
            for listener in server.sockets:
                if listener.family not in (socket.AF_INET, socket.AF_INET6):
                    continue
                host, port = listener.getsockname()[:2]
                if address := network_host(host):
                    scheme = "https" if self.config.is_ssl else "http"
                    show_network_url(f"{scheme}://{address}:{port}")

    async def shutdown(self, sockets=None) -> None:
        # Uvicorn waits for HTTP streams to finish before running lifespan shutdown.
        global stopping
        stopping = True
        notifications.close_streams()
        for display in [broadcast, *displays.values()]:
            if display.timer:
                display.timer.cancel()
        for tab in list(tabs.values()):
            tab.close()
        changed.set()
        history_changed.set()
        await super().shutdown(sockets)


@app.get("/", include_in_schema=False)
@app.get("/admin", include_in_schema=False)
@app.get("/viewer/", include_in_schema=False)
async def index(request: Request) -> FileResponse:
    page = {"/admin": "admin.html", "/viewer/": "viewer/index.html"}.get(request.url.path, "index.html")
    return FileResponse(frontend / page, headers={
        "Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"
    })


@app.get("/manifest.webmanifest", include_in_schema=False)
async def manifest() -> JSONResponse:
    return JSONResponse({
        "name": "Open WebUI Portal",
        "short_name": "Portal",
        "id": "/viewer/",
        "start_url": "/viewer/",
        "scope": "/viewer/",
        "display": "fullscreen",
        "theme_color": "#121212",
        "background_color": "#121212",
        "icons": [
            {"src": f"/pwa/icon-{size}.png", "sizes": f"{size}x{size}", "type": "image/png"}
            for size in (192, 512)
        ],
    }, media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


def wake_devices():
    global changed
    changed.set()
    changed = asyncio.Event()


def notify_devices() -> int:
    global revision
    revision += 1
    wake_devices()
    return revision


store_events.on_data.append(wake_devices)


media = DeviceMedia(notify_devices)
devices = media.devices


def destinations(grant: Grant) -> list[Display]:
    # Libraries predating pairing must not shadow an approved device's name.
    return [d for d in displays.values() if grant.allows(d.device)
            and (not access.REQUIRED or d.device in access.devices)]


def tagged(grant: Grant, tag: str, device: str | None = None) -> list[Display]:
    """Never return an empty list. Without a target, a request would reach every screen."""
    if device or grant.role == "device":
        raise HTTPException(422, "Use device or tag, not both" if device else "A device key only reaches its own device")
    matches = [d for d in destinations(grant) if access.tagged(d.device, tag)]
    if not matches:
        raise HTTPException(404, "No available device has this tag")
    return matches


def resolve(grant: Caller, device: Target | None = None) -> Display:
    if device is None:
        if grant.devices is None:
            return broadcast
        matches = destinations(grant)
    else:
        key = device.strip().casefold()
        if re.fullmatch(r"[0-9a-f]{16}|[0-9a-f]{24}", key):
            visible = grant.role == "admin" or not access.REQUIRED or key in access.devices
            matches = [displays[key]] if visible and key in displays and grant.allows(key) else []
        else:
            matches = [d for d in destinations(grant) if d.selection.name.casefold() == key]
    if len(matches) > 1:
        raise HTTPException(409, "Specify a device ID from get_portal.")
    if not matches:
        if device and any(access.tagged(d.device, device) for d in destinations(grant)):
            raise HTTPException(404, "This is a tag, not a device. Send it as tag")
        raise HTTPException(404, "Device unavailable")
    return matches[0]


def resolve_screen(grant: Grant, device: str | None) -> Display:
    display = resolve(grant, device)
    if not access.has_screen(display.device):
        raise HTTPException(409, "This device has no screen. Use set_portal_state")
    return display


def connected(display: Display):
    return [tabs[k] for k, info in devices.items() if info and info.id == display.device]


def event_filter(grant, device, keys, start=None, end=None):
    if grant.devices is not None and device:
        device = resolve(grant, device).device
    return EventFilter(device, keys, start, end, grant)


async def capture(grant: Grant, data: MediaRequest, request=None):
    if data.device:
        data.device = resolve(grant, data.device).device
    client = media.target(data.device, data, grant.devices)
    data.device = devices[client].id
    result = await media.capture(data, client, grant.id, request)
    grant.check()
    if access.REQUIRED and data.device not in access.devices:
        raise HTTPException(404, "Device unavailable")
    return result


def screen_state(display: Display) -> dict | None:
    if display.selection.inherit and display.selection.state is None:
        return broadcast.selection.state
    return display.selection.state


def screen_layer(display: Display) -> Layer:
    page = broadcast if display.selection.inherit else display
    return Layer(page.content, screen_state(display) or {}, files=page.files, owner=page.selection.owner,
                 stores=page.selection.stores)


def schedule(display: Display):
    if (deadline := display.selection.expires_at) is not None:
        remaining = deadline - time.time()
        if remaining <= 0:
            expire(display)
        else:
            display.timer = asyncio.get_running_loop().call_later(remaining, expire, display)


def expire(display: Display):
    display.select()
    publish(display, expired=True)


def publish(display: Display, *, expired: bool = False):
    global page_version
    if display is broadcast:
        page_version += 1
    schedule(display)
    targets = displays.values() if display is broadcast else [display]
    for dest in targets:
        if display is broadcast:
            if access.REQUIRED and (dest.device not in access.devices or not access.has_screen(dest.device)):
                continue
            # Expiring a broadcast must not interrupt a later device-specific page.
            if expired and not dest.selection.inherit:
                continue
            if not dest.selection.inherit or dest.selection.state is not None:
                dest.select(inherit=True)
        for tab in connected(dest):
            if not (expired and tab.layers[None].trusted):
                tab.replace(None, screen_layer(dest))
    notify_devices()
    notify_history()


# Bind every device report and media upload to the cookie that opened its stream.
bindings: dict[str, str] = {}


def check_tab(request: Request, client: str):
    paired = access.device(request)
    if paired and bindings.get(client) != paired.id:
        raise HTTPException(404, "Device disconnected")
    return paired


def rename(record):
    if record.id not in displays:
        displays[record.id] = Display(history_dir / record.id if persist else None, record.id)
    display = displays[record.id]
    if not record.screen:
        display.selection.inherit = False
    if display.selection.name != record.name:
        display.selection.name = record.name
        if display.saved:
            display.persist()
    for tab in connected(display):
        devices[tab.client].name = record.name
        tab.changed()
    notify_history()


def revoke(owner, removed):
    for device_id in removed:
        display = displays.get(device_id)
        if not display:
            continue
        if display.selection.owner == owner:
            display.select()
        for tab in connected(display):
            job = media.pending.get(tab.client)
            if job and job.owner == owner:
                job.fail(403, "Capture permission revoked")
            for key, layer in list(tab.layers.items()):
                if layer.owner == owner:
                    tab.replace(key, Layer(None))
    notifications.wake.set()
    notifications.wake = asyncio.Event()
    notify_devices()
    notify_history()


def unpair(device_id):
    # A previous run may have saved screens even if this run uses --no-persist.
    folder = history_dir / device_id
    if not re.fullmatch(r"[0-9a-f]{24}", device_id) or history_dir.is_symlink() or folder.is_symlink():
        raise HTTPException(500, "Unsafe device history directory")
    try:
        if folder.exists():
            shutil.rmtree(folder)
    except OSError:
        logging.exception("Could not delete device history")
        raise HTTPException(500, "Could not delete device history") from None

    display = displays.get(device_id)
    if display and display.timer:
        display.timer.cancel()
    for client, bound in list(bindings.items()):
        if bound == device_id:
            bindings.pop(client)
            devices[client] = None
            tabs[client].close()
            if job := media.pending.get(client):
                job.fail(403, "Device unpaired")
    screens.forget(device_id)
    notifications.forget(device_id)
    media.forget(device_id)
    notify_devices()


async def expire_access():
    expired = set()
    while True:
        prune()
        for key in access.keys.values():
            if access.expired(key) and key.id not in expired:
                revoke(key.id, key.devices)
                expired.add(key.id)
            elif not access.expired(key):
                expired.discard(key.id)
        await asyncio.sleep(1)


@app.post("/viewers/{id}", include_in_schema=False, max_body_size=128 * 1024)
async def update_device(id: str, device: Registration | Message | access.DeviceRename, request: Request) -> Response:
    paired = check_tab(request, id)
    tab = tabs.get(id)
    if tab is None:
        raise HTTPException(404, "Device disconnected")
    if isinstance(device, access.DeviceRename):
        if not paired or request.headers.get("origin") != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "Rename from the paired device")
        rename(access.rename_device(paired, device.name))
        return Response(status_code=204)
    if isinstance(device, Message):
        if not devices[id] or not devices[id].screen:
            raise HTTPException(403, "Screen disabled")
        if device.action == "store":
            result = await store_message(tab, device)
            return Response(result.model_dump_json(include={"rev", "data"}) if result else "null", media_type="application/json",
                            headers={"Cache-Control": "no-store"})
        state = tab.message(device)
        if state is not None:
            if tab.layers[None].token == device.token:
                notify_history()
            return Response(json.dumps(state), media_type="application/json", headers={"Cache-Control": "no-store"})
        return Response(status_code=204)
    if not trusted.is_viewer(request) or not device.screen:
        device.trusted = False
    if not device.trusted:
        device.capabilities.trusted = dict.fromkeys(device.capabilities.trusted, "disabled")
    previous = devices[id]
    if paired:
        device.name = paired.name
        if not previous:
            paired.last_seen = datetime.now(UTC)
            access.write("devices.json", access.devices)
    info = media.report(id, BrowserReport(**device.model_dump(exclude={"identity"})), device.identity,
                        paired.id if paired else None)
    if paired and paired.image:
        info.image, info.speaker = True, False
    if info.id not in displays:
        # Duplicate tabs and clients without browser storage have temporary IDs.
        folder = history_dir / info.id if persist and len(info.id) == 24 else None
        displays[info.id] = Display(folder, info.id)
    display = displays[info.id]
    if not previous:
        display.client = id
        initial = tab.layers[None]
        if not display.selection.inherit or initial.content != broadcast.content or not same(initial.agent_state, screen_state(display) or {}):
            tab.replace(None, screen_layer(display))
    if not previous or previous.name != info.name:
        if display.selection.name != info.name:
            display.selection.name = info.name
            if display.saved:
                display.persist()
        notify_history()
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
    check_tab(request, id)
    return await media.upload(id, request)


@app.get(
    "/portal/events", operation_id="get_portal_events",
    response_model=EventPage, responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def get_portal_events(
    request: Request, response: Response, grant: Caller, device: Target | None = None,
    key: Annotated[list[str] | None, Query(description="Repeat to select top-level state keys.")] = None,
    start_time: Timestamp | None = None, end_time: Timestamp | None = None,
    last_event_id: str | None = None,
    resume: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    target: Annotated[Target | None, Query(include_in_schema=False)] = None,
):
    """Read retained state changes from start_time (inclusive) to end_time (exclusive).
    Request text/event-stream for live SSE with optional replay. Resume with Last-Event-ID.
    """
    if target and device and target != device:
        raise HTTPException(422, "Conflicting device and target")
    if resume and last_event_id and resume != last_event_id:
        raise HTTPException(422, "Conflicting event cursors")
    cursor = resume or last_event_id
    try:
        filters = event_filter(grant, device or target, key or [], start_time, end_time)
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
    request: Request, agent: bool = False, viewer: bool = False, target: Target | None = None,
    key: Annotated[list[str] | None, Query()] = None,
    last_event_id: Annotated[str | None, Header()] = None,
    api_key: str | None = Security(api_key_header),
):
    # Check credentials before the streaming response commits a 200 status.
    if agent:
        grant = await verify_api_key(api_key)
        if viewer:
            raise HTTPException(400, "Choose an agent or viewer subscription")
        return notifications.subscribe(event_filter(grant, target, key or []), last_event_id)
    if target or key:
        raise HTTPException(400, "Filters require agent=true")
    if access.REQUIRED:
        if not viewer:
            await verify_admin(await verify_api_key(api_key))
        else:
            request.state.paired = access.device(request)


@app.get("/events", include_in_schema=False, response_class=EventSourceResponse, dependencies=[Depends(no_store)])
async def events(
    request: Request, viewer: bool = False, register: bool = False,
    subscription: Annotated[AsyncIterator[ServerSentEvent] | None, Depends(agent_subscription)] = None,
) -> AsyncIterator[ServerSentEvent]:
    if subscription is not None:
        async for event in subscription:
            yield event
        return
    client = secrets.token_urlsafe(16)
    tab = None
    if viewer:
        if access.REQUIRED:
            bindings[client] = request.state.paired.id
            register = True
        devices[client] = None
        tab = tabs[client] = Session(client, notify_devices, Layer(None) if register else screen_layer(broadcast),
                                     lambda *args: notifications.publish(devices.get(client), *args))
    seen = page_version if tab else -1
    media_token = None
    last_name = None
    store_token, store_versions = None, {}
    try:
        while not stopping:
            event = changed
            if tab:
                if access.REQUIRED:
                    if client not in bindings:
                        yield ServerSentEvent(event="unpaired", data={})
                        return
                    name = access.devices[bindings[client]].name
                    if name != last_name:
                        last_name = name
                        yield ServerSentEvent(event="viewer", data={"name": name})
                # Legacy device streams may listen for broadcasts without registering.
                if not register and devices[client] is None:
                    if seen != page_version:
                        seen = page_version
                        tab.layers[None] = screen_layer(broadcast)
                    elif not same(tab.layers[None].agent_state, broadcast.selection.state or {}):
                        tab.layers[None].agent_state = broadcast.selection.state or {}
                        tab.layers[None].version += 1
                        tab.layers[None].agent_updates += 1
                for update in tab.events():
                    yield update
                layer = tab.layers.get(None)
                if layer and layer.stores:
                    versions = {alias: Stores.records[store].rev for alias in layer.stores
                                if (store := attached_store(layer, alias))}
                    # A new document reads its stores itself. Wake it only for later edits.
                    aliases = [k for k, v in versions.items() if v != store_versions.get(k, v)]
                    if store_token == layer.token and aliases:
                        yield ServerSentEvent(event="stores", data={"token": layer.token, "stores": aliases})
                    store_token, store_versions = layer.token, versions
                media_token, update = media.event(client, media_token)
                if update:
                    yield update
            elif seen != page_version:
                seen = page_version
                yield ServerSentEvent(raw_data=json.dumps(broadcast.content))
            await event.wait()
    finally:
        if tab:
            bindings.pop(client, None)
            tabs.pop(client, None)
            tab.close()
            info = devices[client]
            media.disconnect(client)
            if info:
                display = displays[info.id]
                if display.client == client:
                    display.client = next((k for k, v in devices.items() if v and v.id == info.id), None)
                if info.id in access.devices:
                    access.devices[info.id].last_seen = datetime.now(UTC)
                    access.write("devices.json", access.devices)
                elif not display.client and (len(info.id) != 24 or not display.saved):
                    if display.timer:
                        display.timer.cancel()
                    del displays[info.id]
                notify_history()


preview_token = secrets.token_urlsafe(24)


@app.get("/proxy", include_in_schema=False)
async def proxy(url: str, request: Request, api_key: str | None = Security(api_key_header)) -> Response:
    if access.REQUIRED:
        grant = access.authenticate(api_key or "")
        if not grant or grant.role != "admin":
            token = request.query_params.get("access", "").encode()
            if not secrets.compare_digest(preview_token.encode(), token) and not any(
                       layer.proxy_token and secrets.compare_digest(layer.proxy_token, token)
                       for tab in tabs.values() for layer in tab.layers.values()):
                raise HTTPException(401, "Authorized application required", headers={"Access-Control-Allow-Origin": "*"})
    return await asyncio.to_thread(fetch_proxy, url)


def fetch_proxy(url: str) -> Response:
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


class PortalRequest(ScreenContent):
    """Send HTML to a screen or an independent overlay."""

    duration: float | None = Field(None, ge=0, strict=True, allow_inf_nan=False,
                                   description="Seconds. Overlays default to 10, zero keeps an overlay active.")
    device: Target | None = Field(None, validation_alias=DEVICE, description="Device ID or name. Omit device and tag for every authorized screen.")
    tag: TagTarget | None = None
    overlay: bool = Field(False, strict=True)
    overlay_id: OverlayId | None = Field(None, description="Name to create, replace or clear with overlay=true.")
    id: OverlayId | None = Field(None, json_schema_extra={"deprecated": True}, description="Legacy alias for overlay_id.")
    wait: bool = Field(False, strict=True, description="Wait for portal.resolve(value) or portal.reject(message).")
    timeout: float = Field(30, gt=0, le=120, strict=True, allow_inf_nan=False)
    trusted: bool = Field(False, strict=True, description="Request native APIs on a dedicated origin. Requires device opt-in and an explicit target.")

    stores: Attachments | None = Field(
        None,
        description=(
            "Use screen state for screen-specific data. For data shared across screens or needed after replacement, "
            "call list_stores and reuse a matching store or create one. Attach to one paired device at a time. "
            "In HTML, const s = portal.stores.shopping uses the shopping alias. Read s.data or set "
            "s.onchange = render for initial load and live updates. With write access, await s.update(patch) "
            "merges changes. Null removes keys."
        ),
        examples=[{"shopping": {"id": "Shopping", "access": "write"}}],
    )

    @model_validator(mode="after")
    def check_layer(self):
        if self.tag is not None and (self.device or self.wait):
            raise ValueError("Use device or tag, not both" if self.device else "Wait for one device at a time")
        if self.stores and (not self.device or self.content is None or self.overlay or self.trusted):
            raise ValueError("Stores require a device and sandboxed screen content")
        if self.id is not None:
            if self.overlay_id is not None and self.overlay_id != self.id:
                raise ValueError("Conflicting overlay_id and id")
            self.overlay_id = self.id
        if not self.overlay and (self.overlay_id is not None or self.duration == 0):
            raise ValueError("overlay_id and duration zero require overlay=true")
        if self.content is None and self.wait:
            raise ValueError("Cannot wait while clearing")
        if self.trusted and (not self.device or self.content is None):
            raise ValueError("Trusted applications require a device and content")
        return self


RevisionId = Annotated[int, PathParam(gt=0, description="Revision ID returned by list_portal_history.")]


class PortalState(BaseModel):
    content: str | None = Field(description="HTML currently on screen, or null when idle.")
    state: dict[str, Any] = Field(description="Shared state of this screen, set by agents and by the page.")
    revision: int = Field(description="Pass as since to wait for changes in the same scope.")
    devices: list[ScreenDevice | Device] = Field(description="Connected screens, and every device without one, with their state.")
    # The name up to 0.6, for existing scripts. MCP tools never see it twice.
    viewers: SkipJsonSchema[list[ScreenDevice | Device] | None] = Field(None, exclude_if=lambda value: value is None)


class ApplicationResult(BaseModel):
    ok: bool | None = None
    result: Any = None


@app.get("/portal", operation_id="get_portal")
async def get_portal(response: Response, request: Request, grant: access.StateCaller, device: Target | None = None,
                     tag: TagTarget | None = None,
                     include: Literal["capabilities"] | None = None,
                     since: Annotated[int | None, Field(ge=0)] = None,
                     timeout: Annotated[float, Field(ge=0, le=60, allow_inf_nan=False)] = 30) -> PortalState:
    """Read screens and device state. Target a device by ID or name, or list those with a tag. Use include=capabilities for full
    status or since=revision to wait for changes. Devices with screen=false only have state."""
    response.headers["Cache-Control"] = "no-store"
    own = grant.role == "device"
    # A multi-device key has no shared page. Never substitute the global broadcast.
    group = {d.device for d in tagged(grant, tag, device)} if tag is not None else None
    display = None if group or not device and grant.devices is not None and len(grant.devices) != 1 else resolve(grant, device)
    if own and access.seen(display.device):
        notify_history()
    bare = display is not None and not access.has_screen(display.device)
    deadline = time.monotonic() + timeout
    while True:
        grant.check()
        if device and displays.get(display.device) is not display:
            raise HTTPException(404, "Device disconnected")
        target = tabs.get(display.client) if display else None
        version = target.revision if target else display.revision if bare else revision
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
    screen = target.layers[None] if target else screen_layer(display) if display else Layer(None)
    # Devices without a screen never connect, so list them from their records.
    others = [Device(id=d.device, name=d.selection.name, tags=access.devices[d.device].tags, state=screen_state(d) or {},
                     updated_at=d.updated_at, last_seen=access.devices[d.device].last_seen)
              for d in destinations(grant) if not access.has_screen(d.device) and (not device or d is display) and (not group or d.device in group)]
    # A board only needs its state. Its key does not read the page.
    found = [tabs[k].describe(v, detailed=include == "capabilities") for k, v in devices.items()
             if v and grant.allows(v.id) and displays[v.id].client == k and (not device or k == display.client)
             and (not group or v.id in group)]
    for item in found:
        if record := access.devices.get(item.id):
            item.last_seen, item.tags = record.last_seen, record.tags
    found += others
    return PortalState(content=None if own else screen.content, state=screen.state, revision=version, devices=found,
                       viewers=None if request.headers.get("X-Portal-MCP") else found)


@app.post(
    "/portal/media", operation_id="get_portal_media",
    response_class=Response, max_body_size=1024,
    responses={200: {"content": {mime: {"schema": {"type": "string", "format": "binary"}}
                                 for formats in FORMATS.values() for mime in formats}}},
)
async def get_portal_media(data: MediaRequest, request: Request, grant: Caller) -> Response:
    """Activate a device's enabled camera or microphone and return fresh media. Omit device only when unambiguous."""
    body, mime = await capture(grant, data, request)
    return Response(body, media_type=mime, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


def merge_state(state: dict | None, patch: dict) -> dict:
    merged = merge_patch(state or {}, patch)
    if len(json.dumps(merged).encode()) > MAX_HTML_MB * 1_000_000:
        raise HTTPException(413, f"State exceeds {MAX_HTML_MB} MB")
    return merged


@app.post(
    "/portal/state", operation_id="set_portal_state",
    max_body_size=MAX_HTML_MB * 1_000_000,
    description="Merge fields into portal.state and run portal.onstate without reloading. Null removes a field. "
                "Omit device to update every authorized screen, each with its own copy. Use overlay_id for overlays. "
                "Name a device without a screen, such as a button or light, to set its state directly.",
)
async def set_portal_state(grant: access.StateCaller, state: Annotated[dict[str, Any], Body(
    description="Only the fields to change. Use device or tag, and overlay_id, query parameters for routing.", examples=[{"temperature": 24}]
)], device: Target | None = None, tag: TagTarget | None = None, overlay_id: OverlayId | Literal[""] | None = None) -> Success:
    own = grant.role == "device"
    if own and overlay_id is not None:
        raise HTTPException(422, "A device key only changes the device's own state")
    # Buttons and sensors are only updated by name or tag, never along with every screen.
    targets = tagged(grant, tag, device) if tag is not None else [resolve(grant, device)] if device or own else [d for d in destinations(grant) if access.has_screen(d.device)]
    if own:
        targets[0].limit()
        if access.seen(targets[0].device):
            notify_history()
    global_update = not device and tag is None and grant.devices is None
    pages, layers = [], []
    if overlay_id is None and global_update and broadcast.content is not None:
        pages.append(broadcast)
    for dest in targets:
        clients = connected(dest)
        # A device's own values, and any device without a screen, need no content.
        bare = overlay_id is None and (own or not access.has_screen(dest.device))
        if bare:
            tab = tabs.get(dest.client)
            previous = tab.layers[None].state if tab else screen_state(dest) or {}
        if overlay_id is None and not any(t.layers[None].trusted for t in clients):
            page = broadcast if dest.selection.inherit else dest
            # Devices without their own copy follow the broadcast's.
            if bare or page.content is not None and (not global_update or page is dest or dest.selection.state is not None):
                pages.append(dest)
        layers += [(t, layer) for t in clients if (layer := t.layers.get(overlay_id)) and (bare or layer.content is not None)]
    if not pages and not layers:
        raise HTTPException(409, "Set matching content before sending state")
    if own:
        merged = merge_patch(previous, state)
        if len(json.dumps(merged).encode()) > MAX_STATE:
            raise HTTPException(413, "Device state exceeds 64 KiB")
        changes = {k: merged.get(k) for k in state if not same(previous.get(k), merged.get(k))}
        if not changes:
            return Success(ok=True)
    # Check every copy first, so an update never applies to only some screens.
    for _, layer in layers:
        merge_state(layer.agent_state, state)
    for page, merged in [(page, merge_state(screen_state(page), state)) for page in pages]:
        page.selection.state = merged
        page.persist()
    for tab, layer in layers:
        tab.set_state(layer, state)
    version = notify_devices()
    now = datetime.now(UTC)
    for page in pages:
        page.revision, page.updated_at = version, now
    if own:
        notifications.publish(access.devices[targets[0].device], version, now, changes)
    if overlay_id is None:
        notify_history()
    return Success(ok=True)


@app.get("/portal/history", dependencies=[Depends(no_store)], operation_id="list_portal_history")
async def list_portal_history(grant: Caller, device: Target | None = None) -> list[HistoryEntry]:
    """List one device's saved screens newest first. Omit device for a single assignment or unrestricted broadcast library."""
    return resolve(grant, device).entries()


def current_stores(display: Display) -> Attachments:
    """Stores the screen can use now, so Admin can keep them attached when showing another."""
    layer = screen_layer(display)
    return {alias: Attachment(id=store, access="write" if attached_store(layer, alias, write=True) else "read")
            for alias in layer.stores if (store := attached_store(layer, alias))}


async def history_access(role: Caller, admin: bool = False) -> bool:
    if admin:
        await verify_admin(role)
    return admin


@app.get("/portal/history/events", response_class=EventSourceResponse, include_in_schema=False,
         dependencies=[Depends(no_store)])
async def history_events(
    grant: Caller, admin: Annotated[bool, Depends(history_access)], display: Annotated[Display, Depends(resolve)]
) -> AsyncIterator[ServerSentEvent]:
    """Keep every library in Admin and the selected device's live data in sync."""
    previous = None
    encode = TypeAdapter(Any).dump_json
    device_id = display.device
    while not stopping and grant.valid():
        event = history_changed
        if device_id:
            # Never replay a deleted library to an already-open Admin tab.
            display = displays.get(device_id) or Display(None)
        if not admin:
            snapshot = display.entries()
        else:
            # Previews show what the connected device shows, or its saved state while offline.
            tab = tabs.get(display.client)
            layer = tab.layers.get(None) if tab else None
            if not layer or layer.trusted or layer.content != (broadcast if display.selection.inherit else display).content:
                layer = screen_layer(display)
            snapshot = {
                "stores": {alias: {"id": store, "rev": Stores.records[store].rev}
                           for alias in layer.stores if (store := attached_store(layer, alias))},
                "screens": broadcast.entries(),
                "access": {**access.snapshot(displays), "stores": [
                    s.model_dump(mode="json") for s in Stores.records.values()]},
                "state": layer.state,
                "devices": [{"id": d.device, "name": d.selection.name, "online": access.online(d), "screen": access.has_screen(d.device),
                             "inherit": d.selection.inherit, "screens": d.entries(), "stores": current_stores(d)}
                            for d in displays.values()],
                "overrides": any(not d.selection.inherit or d.selection.state is not None for d in displays.values()),
            }
        # JSON comparison keeps boolean and numeric state updates distinct.
        payload = encode(snapshot)
        if payload != previous:
            previous = payload
            yield ServerSentEvent(raw_data=payload.decode())
        await event.wait()


def notify_history() -> None:
    global history_changed
    history_changed.set()
    history_changed = asyncio.Event()


@app.post("/portal/history", operation_id="save_portal_revision",
          status_code=201, max_body_size=MAX_HTML_MB * 1_000_000)
async def save_portal_revision(grant: Caller, data: SavedScreen, device: Target | None = None) -> HistoryEntry:
    """Save a draft in the selected library. Multi-device keys must specify a device."""
    if grant.role != "admin" and linked_files(data.content):
        raise HTTPException(403, "Only administrators can attach shared files")
    entry = resolve_screen(grant, device).save(data, publish=False)
    notify_history()
    return entry


@app.patch("/portal/history/{id}", operation_id="rename_portal_revision")
async def rename_portal_revision(grant: Caller, id: RevisionId, data: RenameRequest, device: Target | None = None) -> Success:
    """Rename a saved screen in the selected library without changing its live content."""
    display = resolve(grant, device)
    saved = display.read(id).model_copy(update={"title": data.title.strip()})
    display.store(id, saved, display.history[id].created_at.timestamp())
    notify_history()
    return Success(ok=True)


@app.get("/portal/history/{id}", operation_id="get_portal_revision")
async def get_portal_revision(grant: Caller, id: RevisionId, response: Response, device: Target | None = None) -> ScreenContent:
    """Read HTML and duration from the selected device's library or the broadcast library."""
    response.headers["Cache-Control"] = "no-store"
    if grant.role == "admin":
        response.headers["X-Proxy-Access"] = preview_token  # Admin previews every screen with live data.
    return resolve(grant, device).read(id)


@app.post("/portal/history/{id}", operation_id="show_portal_revision")
async def show_portal_revision(
    grant: Caller, id: RevisionId, device: Target | None = None,
    stores: Annotated[Attachments | None, Body(embed=True, description="Shared stores to attach again. Never restored from history.")] = None,
) -> Success:
    """Show a saved revision in the selected library. Restarts the timer, resets state and detaches stores."""
    display = resolve_screen(grant, device)
    display.select(id, display.read(id), owner=grant.id, stores=attachments(grant, display, stores))
    publish(display)
    return Success(ok=True)


@app.delete("/portal/history/{id}", dependencies=[Depends(verify_admin)], operation_id="delete_portal_revision")
async def delete_portal_revision(grant: Caller, id: RevisionId, device: Target | None = None) -> Success:
    """Delete a revision from this library. A live screen stays visible until replaced or restarted."""
    resolve(grant, device).remove(id)
    notify_history()
    return Success(ok=True)


@app.delete("/portal/history", dependencies=[Depends(verify_admin)], operation_id="clear_portal_history")
async def clear_portal_history(grant: Caller, device: Target | None = None) -> Success:
    """Delete one device's history, or the broadcast library if omitted. Keep live screens and uploads."""
    display = resolve(grant, device)
    for key in list(display.history):
        display.remove(key)
    notify_history()
    return Success(ok=True)


async def store_message(tab: Session, message: Message):
    """Run a store call for the running application that owns this token."""
    try:
        op = StoreOperation.model_validate(message.value)
    except ValidationError:
        raise HTTPException(422, "Invalid store request") from None
    tab.limit_store()

    def authorize(write=False):
        store = attached_store(tab.find(message.token)[1], op.store, write=write)
        if not store:
            raise HTTPException(403, "Store access denied")
        return store

    if op.method == "update":
        return await Stores.update_store_data_by_id(authorize(write=True), op.data, f"device:{devices[tab.client].id}", op.rev)
    store = authorize()
    if op.rev == Stores.records[store].rev:
        return None  # The application already has this version.
    result = await Stores.get_store_by_id(store)
    authorize()  # Access may have been revoked during the read.
    return result


app.include_router(stores_router)
app.include_router(stores_admin)


@app.post(
    "/portal",
    operation_id="set_portal", response_model_exclude_unset=True,
    max_body_size=MAX_HTML_MB * 1_000_000,
    description=(
        "Show sandboxed HTML or clear with null. Target a device by ID or name, or several with tag. Omit both for all authorized screens. "
        "Use overlay=true for a click-through overlay, optionally named with overlay_id. "
        "Use wait=true for one device's result. Trusted mode requires device opt-in."
    ),
    openapi_extra={"requestBody": {"content": {
        "text/html": {"schema": {"type": "string"}, "example": "<h1>Hello</h1>"}
    }}},
)
async def set_portal(request: Request, grant: Caller, data: Annotated[PortalRequest, Body(openapi_examples={
    "single": {"summary": "Show HTML", "value": {"content": "<h1>Hello</h1>"}},
    "timed": {"summary": "Show for 10 seconds", "value": {"content": "<h1>Ready</h1>", "duration": 10}},
    "overlay": {"summary": "Show a temporary reminder", "value": {
        "overlay": True, "overlay_id": "reminder", "duration": 10,
        "content": "<div style='position:fixed;bottom:5%;right:3%;padding:1em;background:#222;color:white'>Meeting in 5 minutes</div>"
    }},
    "dismiss": {"summary": "Dismiss the overlay", "value": {"overlay": True, "overlay_id": "reminder", "content": None}},
})]) -> ApplicationResult:
    if grant.role != "admin" and linked_files(data.content):
        raise HTTPException(403, "Only administrators can attach shared files")
    if data.device:
        pages = [resolve_screen(grant, data.device)]
    elif data.tag is not None:
        pages = [d for d in tagged(grant, data.tag) if access.has_screen(d.device)]
        if not pages:
            raise HTTPException(409, "No device with this tag has a screen. Use set_portal_state")
    elif data.wait:
        client = media.target(None, allowed=grant.devices)
        pages = [displays[devices[client].id]]
    elif grant.devices is None:
        pages = [broadcast]
    else:
        pages = [d for d in destinations(grant) if access.has_screen(d.device)]
        if not pages:
            raise HTTPException(403, "No assigned devices with a screen")
    attached = attachments(grant, pages[0], data.stores) if data.stores else {}
    tab = tabs.get(pages[0].client)
    if not tab and (data.wait or data.trusted or (data.device and data.overlay)):
        raise HTTPException(404, "Device unavailable")
    if data.device and tab and data.content is not None and not devices[tab.client].screen:
        raise HTTPException(403, "Screen disabled")
    if data.trusted or data.overlay:
        targets = [tab] if data.wait or data.trusted else [
            t for dest in (pages if data.device or data.tag else destinations(grant)) for t in connected(dest)
        ]
        key = (data.overlay_id or "") if data.overlay else None
        if data.trusted and (not trusted.TRUSTED or not devices[tab.client].trusted):
            raise HTTPException(403, "Trusted mode disabled")
        if data.content is not None and any(key not in t.layers and len(t.layers) - 1 >= MAX_OVERLAYS for t in targets):
            raise HTTPException(409, "Too many overlays")
        duration = data.duration
        if data.overlay and duration is None:
            duration = 0 if data.wait else 10
        files_used = linked_files(data.content)
        for tab in targets:
            if data.content is not None and not devices[tab.client].screen:
                continue
            layer = Layer(data.content, trusted=data.trusted, files=files_used, owner=grant.id)
            if data.wait:
                layer.result = asyncio.get_running_loop().create_future()
            tab.replace(key, layer, duration)
            if data.wait:
                return ApplicationResult(result=await tab.wait(key, layer, data.timeout, request))
        return ApplicationResult(ok=True)
    for display in pages:
        if data.content is not None:
            display.save(SavedScreen(content=data.content, duration=data.duration), publish=True, owner=grant.id, stores=attached)
        else:
            display.select()
        publish(display)
    if data.wait:
        layer = tab.layers[None]
        layer.result = asyncio.get_running_loop().create_future()
        return ApplicationResult(result=await tab.wait(None, layer, data.timeout, request))
    return ApplicationResult(ok=True)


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


@app.get("/files", dependencies=[Depends(verify_admin)], operation_id="list_files")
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
    """Download as administrator, or via the active page's temporary media link."""
    if access.REQUIRED:
        token = request.query_params.get("access", "").encode()
        if not any(name in layer.files and secrets.compare_digest(layer.file_token, token)
                   for tab in tabs.values() for layer in tab.layers.values()):
            await verify_admin(await verify_api_key(api_key))
    elif name not in broadcast.files and not any(
        name in layer.files for tab in tabs.values() for layer in tab.layers.values()
    ):
        await verify_admin(await verify_api_key(api_key))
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
          dependencies=[Depends(verify_admin)], openapi_extra=upload_schema)
def create_file(file: Annotated[UploadFile, Depends(uploaded_file)]) -> FileInfo:
    """Store a file without changing the screen. Duplicate names return 409."""
    return save_file(file, file.filename or "", replace=False)


@app.put("/files/{name}", operation_id="replace_file",
         dependencies=[Depends(verify_admin)], openapi_extra=upload_schema)
def replace_file(name: Filename, file: Annotated[UploadFile, Depends(uploaded_file)]) -> FileInfo:
    """Replace an existing file at the same URL without changing the screen."""
    return save_file(file, name, replace=True)


@app.delete("/files/{name}", dependencies=[Depends(verify_admin)], operation_id="delete_file")
def delete_file(name: Filename) -> Success:
    """Delete a stored file. This does not clear the live screen."""
    file_path(name).unlink()
    return Success(ok=True)


# FastAPI strips null values from OpenAPI examples during schema generation.
examples = app.openapi()["paths"]["/portal"]["post"]["requestBody"]["content"]["application/json"]["examples"]
examples["clear"] = {"summary": "Clear the screen", "value": {"content": None}}


store_events.on_stores.append(notify_history)
store_events.on_data.append(notify_history)
prune = access.install(app, displays, notify_history, rename, revoke, unpair)
screens = images.Screens(app, displays, rename, notify_history, lambda: stopping)
