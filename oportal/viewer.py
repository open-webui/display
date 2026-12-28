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
from pydantic import BaseModel, Field, JsonValue, model_validator

Target = Annotated[str, Field(min_length=1, max_length=64, pattern=r"\S")]
OverlayId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$")]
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


class ViewerReport(BaseModel):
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


class Registration(ViewerReport, extra="forbid"):
    # Only a hash of this browser secret becomes the public, routable ID.
    identity: str | None = Field(None, pattern=r"^[0-9a-f]{64}$")


class Viewer(ViewerReport):
    id: str
    state: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime | None = None
    overlays: list[str] = Field(default_factory=list, description="Active overlay IDs. Empty string denotes unnamed.")


class Message(BaseModel, extra="forbid", allow_inf_nan=False):
    token: str = Field(pattern=r"^[0-9a-f]{32}$")
    action: Literal["update", "resolve", "reject", "stop"]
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


@dataclass
class Layer:
    content: str | None
    data: dict | None = None
    trusted: bool = False
    token: str = field(default_factory=lambda: secrets.token_hex(16))
    owner: str | None = None
    file_token: bytes = field(default_factory=lambda: secrets.token_urlsafe(24).encode())
    proxy_token: bytes | None = None
    data_version: int = 0
    state: dict = field(default_factory=dict)
    timer: asyncio.TimerHandle | None = None
    result: asyncio.Future | None = None
    files: set[str] = field(default_factory=set)

    def close(self, reason: str):
        if self.timer:
            self.timer.cancel()
        if self.result and not self.result.done():
            self.result.set_exception(HTTPException(409, reason))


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

    def changed(self, changes: dict | None = None):
        self.revision = self.notify()
        if changes:
            self.updated_at = datetime.now(timezone.utc)
            self.publish(self.revision, self.updated_at, changes)

    def state(self, trusted: bool = True) -> dict:
        # Sandboxed documents cannot read observations from trusted applications.
        return {key: value for layer in self.layers.values() if trusted or not layer.trusted
                for key, value in layer.state.items()}

    def describe(self, viewer: Viewer, *, detailed: bool) -> Viewer:
        capabilities = viewer.capabilities
        if not detailed:
            # Retain the same context keys and capture readiness. Omitted features
            # require detailed discovery before inferring support or permission.
            capabilities = Capabilities(
                capture=capabilities.capture,
                sandboxed={k: v for k, v in capabilities.sandboxed.items() if v == "available"},
                trusted={k: v for k, v in capabilities.trusted.items() if v in ("available", "granted", "prompt")},
            )
        return viewer.model_copy(update={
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
        self.changed(dict.fromkeys(old.state) if old else None)

    def revoke(self, *, screen: bool):
        for key, layer in list(self.layers.items()):
            if not screen or layer.trusted:
                if key is None and not layer.trusted:
                    # Keep the underlying sandboxed page and expiry, invalidate pending work.
                    if layer.result and not layer.result.done():
                        layer.result.set_exception(HTTPException(403, "Screen disabled"))
                    removed = dict.fromkeys(layer.state)
                    layer.state.clear()
                    layer.token = secrets.token_hex(16)
                    self.changed(removed)
                else:
                    self.replace(key, Layer(None))
        self.changed()

    def close(self):
        removed = dict.fromkeys(self.state())
        for layer in self.layers.values():
            layer.close("Viewer disconnected")
        self.layers.clear()
        self.changed(removed)

    def message(self, message: Message) -> dict | None:
        match = next(((k, v) for k, v in self.layers.items() if v.token == message.token), None)
        if match is None or match[1].content is None:
            raise HTTPException(410, "Application expired")
        key, layer = match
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
            others = {k: v for item in self.layers.values() if item is not layer for k, v in item.state.items()}
            if others.keys() & patch.keys():
                raise HTTPException(409, "Another application owns this state key")
            state = merge_patch(layer.state, patch)
            if len(json.dumps(others | state).encode()) > MAX_STATE:
                raise HTTPException(413, "Viewer state exceeds 64 KiB")
            # Python equates True and 1. Compare JSON types as well as values.
            changes = {k: state.get(k) for k in patch
                       if json.dumps(layer.state.get(k), sort_keys=True) != json.dumps(state.get(k), sort_keys=True)}
            if changes:
                layer.state = state
                self.changed(changes)
            return {"state": self.state(layer.trusted), "owned": layer.state}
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
            version = layer.token, layer.data_version
            if previous == version:
                continue
            self.seen[key] = version
            if previous and previous[0] == layer.token:
                if key is None:
                    yield ServerSentEvent(event="data", data=layer.data)
                else:
                    yield ServerSentEvent(event="overlay-data", data={"id": key, "data": layer.data})
                continue
            payload = {"content": layer.content, "data": layer.data, "token": layer.token,
                       "trusted": layer.trusted}
            if layer.content and "/proxy?" in layer.content and not layer.owner:
                layer.proxy_token = secrets.token_urlsafe(24).encode()
                payload["proxyAccess"] = layer.proxy_token.decode()
            if layer.files:
                payload["fileAccess"] = layer.file_token.decode()
            if key is None:
                yield ServerSentEvent(id=self.client, data=payload)
            else:
                remaining = max(0.001, layer.timer.when() - asyncio.get_running_loop().time()) if layer.timer else 0
                yield ServerSentEvent(event="overlay", data={**payload, "id": key, "duration": remaining})
