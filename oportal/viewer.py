"""Live, connection-scoped screens, overlays and application state."""

import asyncio
import json
import secrets
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from fastapi import HTTPException, Request
from fastapi.sse import ServerSentEvent
from pydantic import AliasChoices, BaseModel, Field, JsonValue, model_validator

Target = Annotated[str, Field(min_length=1, max_length=64, pattern=r"\S")]
TagTarget = Annotated[str, Field(min_length=1, max_length=64, pattern=r"\S",
                                 description="Reach every authorized device with this tag. Use instead of device.")]
OverlayId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$")]
# Portal called devices viewers up to 0.6. Requests can still use the old name.
DEVICE = AliasChoices("device", "viewer")
DEVICES = AliasChoices("devices", "viewers")
MAX_OVERLAYS = 16
MAX_STATE = 64 * 1024


Status = Literal["available", "granted", "prompt", "denied", "disabled", "unsupported", "unknown"]
Feature = Literal["camera", "microphone", "speaker", "speaker_selection", "bluetooth", "usb", "serial", "hid", "midi",
                  "geolocation", "motion", "orientation", "nfc", "webgpu", "webgl", "webassembly",
                  "language_model", "speech_synthesis", "media_recorder"]


class Capabilities(BaseModel, extra="forbid"):
    capture: dict[Feature, Status] = Field(default_factory=dict)
    sandboxed: dict[Feature, Status] = Field(default_factory=dict)
    trusted: dict[Feature, Status] = Field(default_factory=dict)


class BrowserReport(BaseModel):
    width: int = Field(gt=0, description="Viewport width in CSS pixels.")
    height: int = Field(gt=0, description="Viewport height in CSS pixels.")
    fullscreen: bool = False
    theme: Literal["light", "dark"]
    name: str = Field(default="", max_length=64)
    camera: bool = False
    microphone: bool = False
    speaker: bool = False
    screen: bool = True
    trusted: bool = False
    capabilities: Capabilities = Field(default_factory=Capabilities)


class Registration(BrowserReport, extra="forbid"):
    # Only a hash of this browser secret becomes the public, routable ID.
    identity: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")


class Device(BaseModel):
    """Anything agents can address by name. On its own it only has state."""

    id: str
    name: str
    tags: list[str] = Field(default_factory=list, description="Pass one as tag to reach every device that has it.")
    screen: bool = Field(False, description="False for buttons, sensors, lights and scripts. Use set_portal_state, never HTML.")
    state: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime | None = None
    last_seen: datetime | None = Field(None, description="When it last checked in, to the minute.")


class ScreenDevice(BrowserReport, Device):
    """A connected screen, with what its browser reports."""

    screen: bool = Field(True, description="Whether it can show HTML now.")
    image: bool = Field(False, description="Shown as still pictures that refresh every few seconds or slower. "
                                           "No sound, video or animation. Prefer large text and persistent content over short overlays.")
    overlays: list[str] = Field(default_factory=list, description="Active overlay IDs. Empty string denotes unnamed.")


class Message(BaseModel, extra="forbid", allow_inf_nan=False):
    token: str = Field(pattern=r"^[0-9a-f]{32}$")
    action: Literal["update", "resolve", "reject", "stop", "store"]
    value: JsonValue = None

    @model_validator(mode="after")
    def validate_payload(self):
        if self.action == "update" and not isinstance(self.value, dict):
            raise ValueError("Expected an object patch")
        if self.action == "reject" and not isinstance(self.value, str):
            raise ValueError("Expected an error message")
        return self


def merge_patch(state: dict, patch: dict) -> dict:
    """RFC 7396 object merge, without mutating a previously published snapshot."""
    merged = state.copy()
    for key, value in patch.items():
        if value is None:
            merged.pop(key, None)
        elif isinstance(value, dict):
            old = merged.get(key)
            merged[key] = merge_patch(old if isinstance(old, dict) else {}, value)
        else:
            merged[key] = value
    return merged


def same(a, b) -> bool:
    # Python equates True and 1. Compare JSON types as well as values.
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


@dataclass
class Layer:
    content: str | None
    agent_state: dict = field(default_factory=dict)
    trusted: bool = False
    token: str = field(default_factory=lambda: secrets.token_hex(16))
    owner: str | None = None
    file_token: bytes = field(default_factory=lambda: secrets.token_urlsafe(24).encode())
    proxy_token: bytes | None = None
    # Values the application set, on top of the agent's. None hides an agent value.
    app_state: dict = field(default_factory=dict)
    version: int = 0
    agent_updates: int = 0
    timer: asyncio.TimerHandle | None = None
    result: asyncio.Future | None = None
    files: set[str] = field(default_factory=set)
    stores: dict[str, Any] = field(default_factory=dict)

    @property
    def state(self) -> dict:
        return {k: v for k, v in {**self.agent_state, **self.app_state}.items() if v is not None}

    @property
    def published(self) -> dict:
        return {k: v for k, v in self.app_state.items() if v is not None}

    def set_app(self, state: dict, keys):
        """Keep the application's values only where they differ from the agent's."""
        for key in keys:
            if same(state.get(key), self.agent_state.get(key)):
                self.app_state.pop(key, None)
            else:
                self.app_state[key] = state.get(key)
        self.version += 1

    def close(self, reason: str):
        if self.timer:
            self.timer.cancel()
        if self.result and not self.result.done():
            self.result.set_exception(HTTPException(409, reason))


def layer_state(layer: Layer) -> dict:
    # Responses and events can arrive out of order. The version tells the browser which is newer.
    return {"state": layer.state, "published": layer.published, "version": layer.version}


class Session:
    """One connected tab. None is its screen, '' is its legacy unnamed overlay."""

    def __init__(self, client: str, notify: Callable[[], int], screen: Layer,
                 publish: Callable[[int, datetime, dict], None]):
        self.client = client
        self.notify = notify
        self.publish = publish
        self.layers: dict[str | None, Layer] = {None: screen}
        self.revision = 0
        self.updated_at: datetime | None = None
        self.seen: dict[str | None, tuple[str, int]] = {}
        self.allowance = 20.0
        self.last_update = time.monotonic()
        self.store_allowance = 60.0
        self.last_store = time.monotonic()

    def changed(self, changes: dict | None = None):
        self.revision = self.notify()
        if changes:
            self.updated_at = datetime.now(timezone.utc)
            self.publish(self.revision, self.updated_at, changes)

    def state(self) -> dict:
        # Applications own their keys. Agent values can repeat on several layers, and the screen's win.
        layers = list(reversed(self.layers.values()))
        return {k: v for values in [x.state for x in layers] + [x.published for x in layers] for k, v in values.items()}

    def set_state(self, layer: Layer, patch: dict):
        """Merge an agent's update. The latest write wins, and publishes no event."""
        state = merge_patch(layer.state, patch)
        layer.agent_state = merge_patch(layer.agent_state, patch)
        layer.set_app(state, patch.keys() & layer.app_state.keys())
        layer.agent_updates += 1
        self.updated_at = datetime.now(timezone.utc)
        self.changed()

    def describe(self, device: ScreenDevice, *, detailed: bool) -> ScreenDevice:
        capabilities = device.capabilities
        if not detailed:
            # Retain the same context keys and capture readiness. Omitted features
            # require detailed discovery before inferring support or permission.
            capabilities = Capabilities(
                capture=capabilities.capture,
                sandboxed={k: v for k, v in capabilities.sandboxed.items() if v == "available"},
                trusted={k: v for k, v in capabilities.trusted.items() if v in ("available", "granted", "prompt")},
            )
        return device.model_copy(update={
            "capabilities": capabilities,
            "state": self.state(),
            "updated_at": self.updated_at,
            "overlays": [key for key in self.layers if key is not None],
        })

    def replace(self, key: str | None, layer: Layer, duration: float | None = None):
        old = self.layers.get(key)
        if old:
            old.close("Application replaced or dismissed")
        if key is not None and layer.content is None:
            self.layers.pop(key, None)
        else:
            self.layers[key] = layer
            if duration:
                loop = asyncio.get_running_loop()
                layer.timer = loop.call_later(duration, self.replace, key, Layer(None))
        self.changed(dict.fromkeys(old.published) if old else None)

    def revoke(self, *, screen: bool):
        for key, layer in list(self.layers.items()):
            if not screen or layer.trusted:
                if key is None and not layer.trusted:
                    # Keep the underlying sandboxed page and expiry, invalidate pending work.
                    if layer.result and not layer.result.done():
                        layer.result.set_exception(HTTPException(403, "Screen disabled"))
                    removed = {k: layer.agent_state.get(k) for k in layer.app_state}
                    layer.app_state.clear()
                    layer.token = secrets.token_hex(16)
                    self.changed(removed)
                else:
                    self.replace(key, Layer(None))
        self.changed()

    def close(self):
        # A saved screen keeps the agent's values. Everything else ends with the connection.
        removed = {k: layer.agent_state.get(k) if key is None and not layer.trusted else None
                   for key, layer in self.layers.items() for k in layer.app_state}
        for layer in self.layers.values():
            layer.close("Device disconnected")
        self.layers.clear()
        self.changed(removed)

    def find(self, token: str) -> tuple[str | None, Layer]:
        for key, layer in self.layers.items():
            if layer.token == token and layer.content is not None:
                return key, layer
        raise HTTPException(410, "Application expired")

    def limit_store(self):
        now = time.monotonic()
        self.store_allowance = min(60, self.store_allowance + (now - self.last_store) * 20)
        self.last_store = now
        if self.store_allowance < 1:
            raise HTTPException(429, "Too many store requests")
        self.store_allowance -= 1

    def message(self, message: Message) -> dict | None:
        key, layer = self.find(message.token)
        if message.action == "stop":
            self.replace(key, Layer(None))
        elif message.action == "update":
            now = time.monotonic()
            self.allowance = min(20, self.allowance + (now - self.last_update) * 10)
            self.last_update = now
            if self.allowance < 1:
                raise HTTPException(429, "Too many state updates")
            self.allowance -= 1
            patch = message.value
            assert isinstance(patch, dict)
            others = {k: v for item in self.layers.values() if item is not layer for k, v in item.published.items()}
            if others.keys() & patch.keys():
                raise HTTPException(409, "Another application owns this state key")
            previous, state = layer.state, merge_patch(layer.state, patch)
            if len(json.dumps(others | layer.published | {k: state.get(k) for k in patch}).encode()) > MAX_STATE:
                raise HTTPException(413, "Device state exceeds 64 KiB")
            changes = {k: state.get(k) for k in patch if not same(previous.get(k), state.get(k))}
            if changes:
                layer.set_app(state, changes)
                self.changed(changes)
            return layer_state(layer)
        elif not layer.result or layer.result.done():
            raise HTTPException(410, "No pending result")
        elif message.action == "reject":
            layer.result.set_exception(HTTPException(422, str(message.value)[:1024]))
        else:
            layer.result.set_result(message.value)
        return None

    async def wait(self, key: str | None, layer: Layer, timeout: float, request: Request):
        result = layer.result
        assert result is not None
        try:
            async with asyncio.timeout(timeout):
                while not result.done():
                    if await request.is_disconnected():
                        raise HTTPException(499, "Caller disconnected")
                    await asyncio.wait([result], timeout=0.25)
                return result.result()
        except TimeoutError:
            raise HTTPException(504, "Application timed out")
        finally:
            result.cancel()
            layer.result = None
            if key is not None and self.layers.get(key) is layer:
                self.replace(key, Layer(None))

    def events(self) -> Iterator[ServerSentEvent]:
        # Diff snapshots instead of queuing potentially large HTML for slow clients.
        for key in self.seen.keys() - self.layers.keys():
            del self.seen[key]
            yield ServerSentEvent(event="overlay", data={"id": key, "content": None})
        for key, layer in list(self.layers.items()):
            previous = self.seen.get(key)
            version = layer.token, layer.agent_updates
            if previous == version:
                continue
            self.seen[key] = version
            if previous and previous[0] == layer.token:
                yield ServerSentEvent(event="state", data={"token": layer.token, **layer_state(layer)})
                continue
            payload = {"content": layer.content, "token": layer.token, "trusted": layer.trusted, **layer_state(layer)}
            if layer.content and "/proxy?" in layer.content and not layer.owner:
                layer.proxy_token = secrets.token_urlsafe(24).encode()
                payload["proxyAccess"] = layer.proxy_token.decode()
            if layer.stores:
                payload["stores"] = {alias: item.access for alias, item in layer.stores.items()}
            if layer.files:
                payload["fileAccess"] = layer.file_token.decode()
            if key is None:
                yield ServerSentEvent(id=self.client, data=payload)
            else:
                remaining = max(0.001, layer.timer.when() - asyncio.get_running_loop().time()) if layer.timer else 0
                yield ServerSentEvent(event="overlay", data={**payload, "id": key, "duration": remaining})
