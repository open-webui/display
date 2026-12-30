"""Device pairing and server-side API key assignments. Secrets never enter admin snapshots."""

import hashlib
import os
import re
import secrets
import tempfile
import time
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, Security
from fastapi.security import APIKeyHeader
from pydantic import (
    AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, field_validator, model_validator,
)

from .env import DATA_DIR
from .models.stores import Permission, Stores
from .utils import no_store
from .viewer import DEVICES

ROOT = DATA_DIR / "access"
REQUIRED = os.getenv("PORTAL_REQUIRE_APPROVAL", "true").lower() not in {"0", "false", "off", "no"}
API_KEY = os.getenv("PORTAL_API_KEY", "").encode()
ADMIN_KEY = os.getenv("PORTAL_ADMIN_API_KEY")
if not API_KEY and ADMIN_KEY is None:
    raise RuntimeError("Set PORTAL_API_KEY or PORTAL_ADMIN_API_KEY")
if API_KEY and not API_KEY.strip():
    raise RuntimeError("PORTAL_API_KEY must not be blank")
if ADMIN_KEY is not None and (not ADMIN_KEY.strip() or ADMIN_KEY.encode() == API_KEY):
    raise RuntimeError("The admin API key must be non-empty and distinct from the API key")
ADMIN = ADMIN_KEY.encode() if ADMIN_KEY else API_KEY

header = APIKeyHeader(name="X-API-Key", auto_error=False)
Name = Annotated[str, Field(min_length=1, max_length=64, pattern=r"\S")]


def digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class Label(BaseModel, extra="forbid", str_strip_whitespace=True):
    name: Name


def unique_tags(tags: list[str]) -> list[str]:
    return sorted({tag.casefold() for tag in tags})


# Commas separate tags in Admin.
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32, pattern=r"^[^,\x00-\x1f]+$")]
Tags = Annotated[list[Tag], Field(max_length=16), AfterValidator(unique_tags)]


class DeviceSettings(BaseModel, extra="forbid", str_strip_whitespace=True):
    name: Name | None = None
    tags: Tags | None = None


class DeviceRename(Label):
    action: Literal["rename"]


class PairRequest(BaseModel, extra="forbid"):
    identity: str | None = Field(None, pattern=r"^[a-f0-9]{64}$")
    name: str = Field("", max_length=64)


class Approval(Label):
    id: str | None = Field(None, description="Pairing request to approve. Omit to add a device that uses a key.")


class ImageSettings(BaseModel, extra="forbid"):
    """A screen Portal draws itself, for a device that can only show pictures."""

    width: int = Field(ge=64, le=3840)
    height: int = Field(ge=64, le=2160)
    theme: Literal["light", "dark"] = "dark"
    timezone: str = Field("", max_length=64, pattern=r"^[A-Za-z0-9_+/-]*$")
    input: bool = False


class ScreenInput(BaseModel, extra="forbid"):
    """One browser-style event. Pointer positions run from 0 to 1 across the picture."""

    type: Literal["key", "pointer", "text"]
    key: Literal["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Enter", "Escape", "Tab", "Backspace"] | None = None
    x: float = Field(0, ge=0, le=1, allow_inf_nan=False)
    y: float = Field(0, ge=0, le=1, allow_inf_nan=False)
    text: str = Field("", max_length=1024)

    @model_validator(mode="after")
    def check_key(self):
        if (self.type == "key") != (self.key is not None):
            raise ValueError("Key events need a key")
        return self


class CastDevice(BaseModel):
    id: str
    name: str
    host: str
    port: int
    model: str = ""


class Device(Label):
    id: str
    credential_hash: str = ""
    browser: str
    paired_at: AwareDatetime
    last_seen: AwareDatetime
    # Image screens have a link instead of a browser. credential_hash is then the hash of the link's secret.
    image: ImageSettings | None = None
    cast: CastDevice | None = None
    # Lets a board or script read and change this device's state, and nothing else.
    key_hash: str | None = None
    # Agents can send to every device with a tag. A tag never gives access.
    tags: Tags = Field(default_factory=list)

    @property
    def screen(self) -> bool:
        """Only a paired browser or an image link can show content."""
        return bool(self.credential_hash)

    def public(self):
        return {**self.model_dump(mode="json", exclude={"credential_hash", "key_hash"}),
                "screen": self.screen, "key": self.key_hash is not None}


class Pending(Device):
    code: str
    ip: str
    previous: bool


# One level for every store, including new ones, or a level for each chosen store.
StoreAccess = Permission | dict[str, Permission]


class KeySettings(Label):
    devices: set[str] = Field(default_factory=set, validation_alias=DEVICES)
    stores: StoreAccess = Field(default_factory=dict)
    expires_at: AwareDatetime | None = None


class KeyEdit(BaseModel, extra="forbid", str_strip_whitespace=True):
    name: Name | None = None
    devices: set[str] | None = Field(None, validation_alias=DEVICES)
    stores: StoreAccess | None = None
    expires_at: AwareDatetime | None = None

    @field_validator("name", "devices", "stores")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Cannot be null")
        return value


class Key(KeySettings):
    id: str
    hash: str
    created_at: AwareDatetime
    version: int = Field(default_factory=lambda: secrets.randbits(128), exclude=True)

    def public(self):
        return self.model_dump(mode="json", exclude={"hash"})


class Grant(BaseModel):
    model_config = ConfigDict(frozen=True)
    role: Literal["agent", "admin", "scoped", "device"]
    id: str | None = None
    devices: frozenset[str] | None = None
    version: int = 0
    key_hash: str | None = None

    def allows(self, device: str):
        return self.devices is None or device in self.devices

    def valid(self):
        if self.role == "device":
            return any(d.key_hash == self.key_hash for d in devices.values() if d.id in self.devices)
        if self.id is None:
            return True
        key = keys.get(self.id)
        return key is not None and key.version == self.version and not expired(key)

    def check(self):
        if not self.valid():
            raise HTTPException(401, "Key expired, revoked or changed")


def read(filename, model):
    path = ROOT / filename
    if ROOT.is_symlink() or path.is_symlink():
        raise RuntimeError("Access files cannot be symlinks")
    if not path.exists():
        return {}
    return {item.id: item for item in TypeAdapter(list[model]).validate_json(path.read_bytes())}


def write(filename, records):
    if ROOT.is_symlink():
        raise RuntimeError("Access directory cannot be a symlink")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        tmp = Path(folder) / filename
        tmp.touch(mode=0o600)
        tmp.write_bytes(TypeAdapter(list).dump_json(list(records.values())))
        tmp.replace(ROOT / filename)


devices: dict[str, Device] = read("viewers.json", Device)
keys: dict[str, Key] = read("keys.json", Key)
pending: dict[str, Pending] = {}
attempts = deque()
denied: dict[str, float] = {}
# Hashes of the cookies Portal gives its own image renderer, by viewer. Never saved.
renderers: dict[str, str] = {}
# Viewers whose picture is on a Google Cast device now.
casting: set[str] = set()


def store_access(owner: str | None, store: str) -> Permission | None:
    """Server keys can use every store. Scoped keys need an explicit grant."""
    if owner is None:
        return "write"
    key = keys.get(owner)
    if not key or expired(key):
        return None
    return key.stores if isinstance(key.stores, str) else key.stores.get(store)


def can_create_stores(owner: str | None) -> bool:
    key = keys.get(owner) if owner else None
    return owner is None or (key is not None and not expired(key) and key.stores == "write")


def forget_store(store):
    updated = {id: key.model_copy(update={"stores": {s: p for s, p in key.stores.items() if s != store}})
               for id, key in keys.items() if isinstance(key.stores, dict) and store in key.stores}
    if updated:
        write("keys.json", {**keys, **updated})
        keys.update(updated)


def expired(key):
    return key.expires_at is not None and key.expires_at <= datetime.now(UTC)


def authenticate(secret: str) -> Grant | None:
    if secrets.compare_digest(secret.encode(), ADMIN):
        return Grant(role="admin")
    if API_KEY and secrets.compare_digest(secret.encode(), API_KEY):
        return Grant(role="agent")
    hashed = digest(secret)
    for key in keys.values():
        if secrets.compare_digest(hashed, key.hash) and not expired(key):
            return Grant(role="scoped", id=key.id, devices=frozenset(key.devices), version=key.version)


async def verify_api_key(api_key: str | None = Security(header)) -> Grant:
    grant = authenticate(api_key or "")
    if not grant:
        raise HTTPException(401, "Invalid API key", headers={"WWW-Authenticate": "APIKey"})
    return grant


Caller = Annotated[Grant, Depends(verify_api_key)]


async def verify_state_key(api_key: str | None = Security(header)) -> Grant:
    """Also accept a device's own key. Every other route and MCP rejects those."""
    if REQUIRED and api_key:
        hashed = digest(api_key)
        for item in devices.values():
            if item.key_hash and secrets.compare_digest(item.key_hash, hashed):
                return Grant(role="device", devices=frozenset({item.id}), key_hash=hashed)
    return await verify_api_key(api_key)


StateCaller = Annotated[Grant, Depends(verify_state_key)]


def has_screen(viewer: str | None) -> bool:
    item = devices.get(viewer) if REQUIRED and viewer else None
    return item is None or item.screen


def seen(viewer: str) -> bool:
    """Record that a device checked in. Returns whether Admin should hear about it."""
    item, now = devices[viewer], datetime.now(UTC)
    # Boards can poll every second or two. Once a minute is enough for the disk.
    stale = item.last_seen == item.paired_at or (now - item.last_seen).total_seconds() >= 60
    if stale:
        item.last_seen = now
        write("viewers.json", devices)
    return stale


async def verify_admin(grant: Caller):
    if grant.role != "admin":
        raise HTTPException(403, "Admin API key required")


def cookie(request: Request):
    if request.url.scheme == "https":
        return "__Host-portal"
    return f"portal_local_{request.url.port or 80}"


def credential(request: Request):
    return digest(request.cookies.get(cookie(request), ""))


def paired(hashed: str) -> Device | None:
    if viewer := renderers.get(hashed):
        return devices.get(viewer)
    # An image link only shows pictures. It never works as a viewer's cookie.
    return next((d for d in devices.values() if not d.image and secrets.compare_digest(d.credential_hash, hashed)), None)


def device(request: Request) -> Device | None:
    if not REQUIRED:
        return None
    if item := paired(credential(request)):
        return item
    raise HTTPException(401, "Device approval required")


def browser(agent: str):
    product = next((label for marker, label in (
        ("Edg/", "Edge"), ("Firefox/", "Firefox"), ("Chrome/", "Chrome"), ("Safari/", "Safari")
    ) if marker in agent), "Browser")
    system = next((label for marker, label in (
        ("Android", "Android"), ("iPhone", "iOS"), ("iPad", "iPadOS"), ("Macintosh", "macOS"),
        ("Windows", "Windows"), ("Linux", "Linux")
    ) if marker in agent), "")
    return product + (" · " + system if system else "")


def online(display) -> bool:
    """Whether the screen is in front of someone. Drawing a picture is not enough for a Cast device."""
    record = devices.get(display.device)
    return display.device in casting if record and record.cast else bool(display.client)


def snapshot(displays):
    return {
        "required": REQUIRED,
        "pending": [p.model_dump(mode="json", exclude={"credential_hash", "key_hash", "last_seen"}) for p in pending.values()],
        "paired": [dict(d.public(),
                        online=d.id in displays and online(displays[d.id])) for d in devices.values()] if REQUIRED else [],
        "keys": [k.public() for k in keys.values()],
    }


def reserved_name(name):
    return name.casefold() in {"all screens", "all devices", "all viewers"} or re.fullmatch(r"[a-fA-F0-9]{16}|[a-fA-F0-9]{24}", name)


def validate_name(name, viewer_id):
    if (reserved_name(name)
            or any(d.name.casefold() == name.casefold() and d.id != viewer_id for d in devices.values())):
        raise HTTPException(409, "Choose a different device name")


def rename_device(device: Device, name: str) -> Device:
    validate_name(name, device.id)
    record = device.model_copy(update={"name": name})
    write("viewers.json", {**devices, device.id: record})
    devices[device.id] = record
    return record


def tagged(viewer: str, tag: str) -> bool:
    return REQUIRED and viewer in devices and tag.strip().casefold() in devices[viewer].tags


def install(app, displays, changed, rename, revoke, unpair):
    router = APIRouter(dependencies=[Depends(no_store)], include_in_schema=False)
    admin = APIRouter(prefix="/admin", dependencies=[Depends(verify_admin)], include_in_schema=False)

    def prune():
        now = time.time()
        for key, entry in list(pending.items()):
            # A waiting browser polls every few seconds. Drop its request once it stops.
            if now - entry.last_seen.timestamp() >= 20 or now - entry.paired_at.timestamp() >= 300:
                pending.pop(key)
                changed()
        for key, until in list(denied.items()):
            if until <= now:
                denied.pop(key)
        while attempts and attempts[0][0] <= now - 60:
            attempts.popleft()

    @router.post("/pairings", max_body_size=2048)
    async def pair(body: PairRequest, request: Request, response: Response):
        if not REQUIRED:
            return {"status": "open"}
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            raise HTTPException(403, "Invalid pairing origin")
        prune()
        hashed = credential(request)
        if known := paired(hashed):
            return {"status": "approved", "id": known.id, "name": known.name}
        for item in pending.values():
            if item.credential_hash == hashed:
                item.last_seen = datetime.now(UTC)
                return {"status": "pending", "id": item.id, "code": item.code}
        ip = request.client.host if request.client else ""
        if len(pending) >= 128 or len(attempts) >= 256 or sum(a == ip for _, a in attempts) >= 20:
            raise HTTPException(429, "Too many pairing requests", headers={"Retry-After": "60"})
        attempts.append((time.time(), ip))
        previous = digest(body.identity)[:24] if body.identity else None
        restore = previous in displays and previous not in devices and previous not in pending
        viewer_id = previous if restore else secrets.token_hex(12)
        name = displays[viewer_id].selection.name if restore else body.name.strip()
        if (not name or reserved_name(name)
                or any(v.name.casefold() == name.casefold() for v in [*devices.values(), *pending.values()])):
            name = f"Device {viewer_id[:6]}"
        token = secrets.token_urlsafe(32)
        code = f"{secrets.randbelow(1000000):06}"
        while any(p.code == code for p in pending.values()):
            code = f"{secrets.randbelow(1000000):06}"
        now = datetime.now(UTC)
        pending[viewer_id] = Pending(id=viewer_id, name=name, ip=ip, code=code, previous=restore,
                                     browser=browser(request.headers.get("user-agent", "")), credential_hash=digest(token),
                                     paired_at=now, last_seen=now)
        response.set_cookie(cookie(request), token, max_age=34560000, httponly=True,
                            secure=request.url.scheme == "https", samesite="strict", path="/")
        changed()
        return {"status": "pending", "id": viewer_id, "code": code}

    @router.get("/pairings/{id}")
    async def status(id: str, request: Request):
        hashed = credential(request)
        if id in pending and pending[id].credential_hash == hashed:
            pending[id].last_seen = datetime.now(UTC)
        prune()
        if id in devices and devices[id].credential_hash == hashed:
            return {"status": "approved", "id": id, "name": devices[id].name}
        if hashed in denied:
            return {"status": "denied"}
        if id not in pending or pending[id].credential_hash != hashed:
            raise HTTPException(404, "Pairing unavailable")
        return {"status": "pending", "id": id, "code": pending[id].code}

    def new_key(record: Device) -> str:
        """Give a device a new key. The old one stops working."""
        token = "od_" + secrets.token_urlsafe(32)
        record = record.model_copy(update={"key_hash": digest(token)})
        write("viewers.json", {**devices, record.id: record})
        devices[record.id] = record
        rename(record)
        return token

    def known(id: str) -> Device:
        if not REQUIRED or id not in devices:
            raise HTTPException(404, "Device unavailable")
        return devices[id]

    @admin.post("/devices/{id}/key")
    async def replace_key(id: str):
        return {"key": new_key(known(id))}

    @admin.delete("/devices/{id}/key")
    async def remove_key(id: str):
        record = known(id)
        if not record.screen:
            raise HTTPException(409, "This device only has a key. Delete the device instead")
        record = record.model_copy(update={"key_hash": None})
        write("viewers.json", {**devices, id: record})
        devices[id] = record
        changed()
        return {"ok": True}

    @admin.get("/devices")
    async def list_devices():
        prune()
        data = snapshot(displays)
        del data["keys"]
        return data

    @admin.post("/devices")
    async def approve(body: Approval):
        prune()
        if body.id is None:
            if not REQUIRED:
                raise HTTPException(409, "Device keys need device approval turned on")
            viewer = secrets.token_hex(12)
            validate_name(body.name, viewer)
            now = datetime.now(UTC)
            token = new_key(Device(id=viewer, name=body.name, browser="Device key", paired_at=now, last_seen=now))
            return {"id": viewer, "name": body.name, "key": token}
        item = pending.get(body.id)
        if not item or not REQUIRED:
            raise HTTPException(404, "Pairing request expired")
        validate_name(body.name, item.id)
        record = Device(**item.model_dump(exclude={"ip", "code", "previous"}))
        record.name = body.name
        record.paired_at = datetime.now(UTC)
        write("viewers.json", {**devices, item.id: record})
        devices[item.id] = record
        pending.pop(item.id)
        rename(record)
        return {"id": item.id, "name": body.name}

    @admin.patch("/devices/{id}")
    async def update_device(id: str, body: DeviceSettings):
        record = known(id)
        changes = body.model_dump(exclude_none=True)
        if body.name:
            validate_name(body.name, id)
        record = record.model_copy(update=changes)
        write("viewers.json", {**devices, id: record})
        devices[id] = record
        rename(record)
        return {"ok": True}

    @admin.delete("/pairings/{id}")
    async def deny_pairing(id: str):
        item = pending.pop(id, None)
        if not item:
            raise HTTPException(404, "Pairing request expired")
        denied[item.credential_hash] = time.time() + 300
        changed()
        return {"ok": True}

    @admin.delete("/devices/{id}")
    async def remove_device(id: str):
        if id in pending:  # Older clients deny pairing requests through this route.
            return await deny_pairing(id)
        if not REQUIRED or id not in devices:
            raise HTTPException(404, "Device unavailable")
        for key in list(keys.values()):
            if id in key.devices:
                save_key(key.model_copy(update={"devices": key.devices - {id}}))
        # Keep the pairing available for retry if deleting its library fails.
        unpair(id)
        write("viewers.json", {k: v for k, v in devices.items() if k != id})
        del devices[id]
        displays.pop(id, None)
        changed()
        return {"ok": True}

    def save_key(key: Key):
        previous = keys.get(key.id)
        key.version = secrets.randbits(128)
        eligible = devices if REQUIRED else displays
        if any(v not in eligible or len(v) != 24 for v in key.devices):
            raise HTTPException(422, "Select known, persistent devices")
        # A key may still name stores from a previously configured database.
        known = {*Stores.records, *(previous.stores if previous and isinstance(previous.stores, dict) else ())}
        if isinstance(key.stores, dict) and key.stores.keys() - known:
            raise HTTPException(422, "Select known stores")
        write("keys.json", {**keys, key.id: key})
        keys[key.id] = key
        if previous:
            revoke(key.id, previous.devices - key.devices)
        changed()

    @admin.get("/keys")
    async def list_keys():
        return [k.public() for k in keys.values()]

    @admin.post("/keys", status_code=201)
    async def create_key(body: KeySettings):
        if not body.devices and not body.stores:
            raise HTTPException(422, "Select at least one device or store")
        token = "op_" + secrets.token_urlsafe(32)
        key = Key(**body.model_dump(), id=secrets.token_hex(12), hash=digest(token), created_at=datetime.now(UTC))
        if expired(key):
            raise HTTPException(422, "Expiration must be in the future")
        save_key(key)
        return {**key.public(), "key": token}

    @admin.patch("/keys/{id}")
    async def update_key(id: str, body: KeyEdit):
        if id not in keys:
            raise HTTPException(404, "Key unavailable")
        key = keys[id].model_copy(update=body.model_dump(exclude_unset=True))
        if expired(key):
            raise HTTPException(422, "Expiration must be in the future")
        save_key(key)
        return key.public()

    @admin.delete("/keys/{id}")
    async def delete_key(id: str):
        if id not in keys:
            raise HTTPException(404, "Key unavailable")
        write("keys.json", {k: v for k, v in keys.items() if k != id})
        key = keys.pop(id)
        revoke(id, key.devices)
        changed()
        return {"ok": True}

    router.include_router(admin)
    app.include_router(router)
    return prune
