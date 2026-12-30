"""Short-lived requests routed to individual device connections."""

import asyncio
import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from fastapi import HTTPException, Request, Response
from fastapi.sse import ServerSentEvent
from pydantic import BaseModel, Field, model_validator

from .viewer import DEVICE, BrowserReport, ScreenDevice

if TYPE_CHECKING:
    from .access import Grant

MediaType = Literal["image", "audio", "video"]
FORMATS = {
    "image": ("image/jpeg",),
    "audio": ("audio/webm", "audio/mp4", "audio/ogg"),
    "video": ("video/webm", "video/mp4"),
}
MAX_MEDIA = 16 * 1024 * 1024
TIMEOUT_MARGIN = 15
ERRORS = {
    "denied": (403, "Capture disabled or permission denied"),
    "cancelled": (403, "Capture cancelled by device"),
    "unavailable": (404, "Input unavailable"),
    "busy": (409, "Device busy"),
    "failed": (502, "Device could not capture media"),
    "timeout": (504, "Capture timed out"),
}


class MediaRequest(BaseModel, extra="forbid", strict=True):
    type: MediaType
    device: str | None = Field(None, validation_alias=DEVICE, max_length=64, pattern=r"\S", description="Device ID or unique name.")
    duration: float | None = Field(None, gt=0, le=30, description="Recording seconds, default 5.")
    audio: bool = Field(False, description="Include microphone audio with video.")

    @model_validator(mode="after")
    def validate_options(self):
        if self.type == "image" and self.duration is not None:
            raise ValueError("Omit duration for images")
        if self.type != "video" and self.audio:
            raise ValueError("Only video accepts an additional audio track")
        return self

    def allowed(self, device: ScreenDevice) -> bool:
        if self.type == "audio":
            return device.microphone
        return device.camera and (not self.audio or device.microphone)


@dataclass
class Capture:
    request: MediaRequest
    result: asyncio.Future[tuple[bytes, str]]
    token: str = field(default_factory=lambda: secrets.token_urlsafe(32))
    owner: str | None = None
    claimed: bool = False

    def fail(self, status: int, detail: str) -> None:
        if not self.result.done():
            self.result.set_exception(HTTPException(status, detail))


class DeviceMedia:
    def __init__(self, notify: Callable[[], None]):
        self.notify = notify
        self.devices: dict[str, ScreenDevice | None] = {}
        self.pending: dict[str, Capture] = {}
        # One-shot MCP resources are retained until read, expired or deleted with their device.
        self.videos: dict[str, tuple[bytes, str, "Grant", str]] = {}
        self.video_slots = asyncio.Semaphore(4)

    def discard_video(self, key: str):
        if self.videos.pop(key, None):
            self.video_slots.release()

    def forget(self, device_id: str):
        for key, (_, _, _, owner) in list(self.videos.items()):
            if owner == device_id:
                self.discard_video(key)

    def report(self, client: str, report: BrowserReport, identity: str | None = None, paired_id: str | None = None) -> ScreenDevice:
        if client not in self.devices:
            raise HTTPException(404, "Device disconnected")
        previous = self.devices[client]
        public_id = previous.id if previous else secrets.token_hex(8)
        if paired_id:
            public_id = paired_id
        elif identity and not previous:
            stable = hashlib.sha256(identity.encode()).hexdigest()[:24]
            # Duplicated tabs share local preferences but must remain separately targetable.
            if not any(v and v.id == stable for v in self.devices.values()):
                public_id = stable
        device = ScreenDevice(id=public_id, **report.model_dump())
        device.name = device.name.strip() or f"Device {public_id[:6]}"
        self.devices[client] = device
        job = self.pending.get(client)
        if job and not job.request.allowed(device):
            job.fail(*ERRORS["denied"])
        return device

    def disconnect(self, client: str) -> None:
        self.devices.pop(client, None)
        if job := self.pending.get(client):
            job.fail(404, "Device disconnected")

    def target(self, name: str | None, request: MediaRequest | None = None, allowed: frozenset[str] | None = None) -> str:
        # One physical browser may have multiple tabs. Use its latest active connection.
        latest = {v.id: (k, v) for k, v in self.devices.items() if v and (allowed is None or v.id in allowed)}
        candidates = dict(latest.values())
        if name:
            target = name.strip().casefold()
            by_id = {k: v for k, v in candidates.items() if target == v.id}
            candidates = by_id or {k: v for k, v in candidates.items() if target == v.name.casefold()}
        if not candidates:
            raise HTTPException(404, "Device unavailable")
        if not name and request:
            candidates = {k: v for k, v in candidates.items() if request.allowed(v)}
        if len(candidates) > 1:
            raise HTTPException(409, "Multiple devices match. Specify a device ID from get_portal.")
        if not candidates:
            raise HTTPException(*ERRORS["denied"])
        client, device = next(iter(candidates.items()))
        if request and not request.allowed(device):
            raise HTTPException(*ERRORS["denied"])
        return client

    async def capture(self, request: MediaRequest, client: str, owner: str | None, caller: Request | None = None) -> tuple[bytes, str]:
        if client in self.pending:
            raise HTTPException(*ERRORS["busy"])
        if len(self.pending) >= 4:
            raise HTTPException(429, "Too many simultaneous captures")
        job = Capture(request, asyncio.get_running_loop().create_future(), owner=owner)
        self.pending[client] = job
        self.notify()
        duration = 0 if request.type == "image" else request.duration or 5
        try:
            async with asyncio.timeout(duration + TIMEOUT_MARGIN):
                if caller:
                    while not job.result.done():
                        if await caller.is_disconnected():
                            raise HTTPException(499, "Caller disconnected")
                        await asyncio.wait([job.result], timeout=0.25)
                return await job.result
        except TimeoutError:
            raise HTTPException(*ERRORS["timeout"]) from None
        finally:
            self.pending.pop(client, None)
            job.result.cancel()
            self.notify()

    def event(self, client: str, previous: str | None) -> tuple[str | None, ServerSentEvent | None]:
        job = self.pending.get(client)
        token = job.token if job else None
        if token == previous:
            return token, None
        # A transition to null cancels the previous capture, even on caller timeout.
        if not job:
            return None, ServerSentEvent(event="media", raw_data="null")
        data = {**job.request.model_dump(exclude={"device"}), "token": token}
        return token, ServerSentEvent(event="media", data=data)

    async def upload(self, client: str, request: Request) -> Response:
        job = self.pending.get(client)
        token = request.headers.get("X-Portal-Token", "").encode()
        if not job or job.claimed or job.result.done() or not secrets.compare_digest(token, job.token.encode()):
            raise HTTPException(404, "No matching capture")
        job.claimed = True
        if error := request.headers.get("X-Portal-Error"):
            job.fail(*ERRORS.get(error, ERRORS["failed"]))
            return Response(status_code=204)

        mime = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        try:
            if mime not in FORMATS[job.request.type]:
                raise HTTPException(415, "Unexpected capture format")
            body = bytearray()
            async for chunk in request.stream():
                if job.result.done():
                    raise HTTPException(410, "Capture expired")
                if len(body) + len(chunk) > MAX_MEDIA:
                    raise HTTPException(413, "Capture exceeds 16 MiB")
                body.extend(chunk)
            if not body or not valid_container(body, mime):
                raise HTTPException(415, "Invalid capture data")
        except HTTPException as exc:
            job.fail(exc.status_code, exc.detail)
            raise
        except BaseException:
            job.fail(*ERRORS["failed"])
            raise
        if job.result.done():
            raise HTTPException(410, "Capture expired")
        job.result.set_result((bytes(body), mime))
        return Response(status_code=204)


def valid_container(body: bytearray, mime: str) -> bool:
    match mime.split("/")[1]:
        case "jpeg":
            return body.startswith(b"\xff\xd8\xff")
        case "webm":
            return body.startswith(b"\x1a\x45\xdf\xa3")
        case "mp4":
            return body[4:8] == b"ftyp"
        case "ogg":
            return body.startswith(b"OggS")
    return False
