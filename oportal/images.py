"""Picture links for devices without a browser, and showing them on Google Cast."""

import asyncio
import logging
import re
import secrets
from datetime import UTC, datetime
from ipaddress import ip_address
from typing import Annotated, Literal

import segno
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import Field

from . import access, cast
from .access import Device, ImageSettings, Label, ScreenInput, CastDevice
from .renderer import MISSING, Renderer
from .utils import no_store

FORMATS = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}


class NewScreen(Label):
    image: ImageSettings
    cast: str | None = Field(None, description="ID of a device returned by the search.")


class HideLinks(logging.Filter):
    """Anyone with a picture link can see its screen. Keep the links out of access logs."""

    def filter(self, record):
        if isinstance(record.args, tuple):
            record.args = tuple(re.sub(r"/screen/[\w-]+", "/screen/…", a) if isinstance(a, str) else a for a in record.args)
        return True


def matches(header: str | None, tag: str) -> bool:
    return any(item.strip().removeprefix("W/").strip('"') in (tag, "*") for item in (header or "").split(","))


class Screens:
    def __init__(self, app, displays, rename, changed, stopping):
        self.displays = displays
        self.rename = rename
        self.changed = changed
        self.stopping = stopping
        self.renderer = Renderer(lambda viewer: bool(displays.get(viewer) and displays[viewer].client))
        self.found: dict[str, CastDevice] = {}
        self.casts: dict[str, asyncio.Task] = {}
        self.connecting: set[str] = set()
        self.closing: set[asyncio.Task] = set()
        logging.getLogger("uvicorn.access").addFilter(HideLinks())
        self.install(app)

    def forget(self, viewer: str):
        """End this viewer's pictures after it is deleted or its link changes."""
        if task := self.casts.pop(viewer, None):
            task.cancel()
        self.close(viewer)

    def close(self, viewer: str):
        if viewer in self.renderer.pages:
            task = asyncio.create_task(self.renderer.close(viewer))
            self.closing.add(task)
            task.add_done_callback(self.closing.discard)

    async def stop(self):
        casts = list(self.casts.values())
        for task in casts:
            task.cancel()
        await asyncio.gather(*casts, return_exceptions=True)
        await self.renderer.stop()

    def find(self, secret: str) -> Device:
        hashed = access.digest(secret)
        for item in access.devices.values():
            if item.image and secrets.compare_digest(item.credential_hash, hashed):
                return item
        raise HTTPException(404, "Screen unavailable")

    def renew(self, device: Device) -> str:
        """Give the screen a new link. The old one stops working."""
        secret = secrets.token_urlsafe(32)
        record = device.model_copy(update={"credential_hash": access.digest(secret)})
        access.write("viewers.json", {**access.devices, device.id: record})
        access.devices[device.id] = record
        return f"/screen/{secret}.jpg"

    async def show(self, device: Device, server: tuple[str, int]):
        if device.id in self.connecting:
            raise HTTPException(409, "Already connecting to this device")
        self.connecting.add(device.id)
        try:
            await self.start(device, server)
        finally:
            self.connecting.discard(device.id)

    async def start(self, device: Device, server: tuple[str, int]):
        if running := self.casts.get(device.id):
            running.cancel()
            # Let it close its page before opening another.
            await asyncio.gather(running, return_exceptions=True)
        target = device.cast
        assert target
        base = f"http://{cast.local_address(target.host)}:{server[1]}"
        # Draw once first, so a problem here is reported instead of leaving a blank screen.
        assert device.image
        await self.renderer.picture(device.id, device.image, server, "jpg")
        path = self.renew(device)

        async def picture():
            current = access.devices.get(device.id)
            if not current or not current.image:
                raise asyncio.CancelledError
            return (await self.renderer.picture(device.id, current.image, server, "jpg"))[1]

        started = asyncio.get_running_loop().create_future()
        task = asyncio.create_task(cast.play(target, base + path, picture, started))
        self.casts[device.id] = task

        def ended(_):
            # A newer attempt may already have replaced this one.
            if self.casts.get(device.id) in (None, task):
                self.casts.pop(device.id, None)
                access.casting.discard(device.id)
                self.close(device.id)
                self.changed()

        task.add_done_callback(ended)
        await started
        if self.casts.get(device.id) is task:
            access.casting.add(device.id)
            self.changed()

    def install(self, app):
        router = APIRouter(include_in_schema=False)
        admin = APIRouter(prefix="/admin", dependencies=[Depends(access.verify_admin), Depends(no_store)], include_in_schema=False)

        @router.get("/screen/{secret}.{format}")
        async def picture(secret: str, format: Literal["jpg", "jpeg", "png"], request: Request,
                          wait: Annotated[float, Query(ge=0, le=30, allow_inf_nan=False)] = 0) -> Response:
            deadline = asyncio.get_running_loop().time() + wait
            while True:
                device = self.find(secret)
                assert device.image
                data, tag = await self.renderer.picture(device.id, device.image, request.scope["server"], format.replace("jpeg", "jpg"))
                device.last_seen = datetime.now(UTC)
                headers = {"ETag": f'"{tag}"', "Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
                if not matches(request.headers.get("if-none-match"), tag):
                    return Response(data, media_type=FORMATS[format], headers=headers)
                if asyncio.get_running_loop().time() >= deadline or self.stopping():
                    return Response(status_code=304, headers=headers)
                if await request.is_disconnected():
                    return Response(status_code=499)
                await asyncio.sleep(1)

        @router.post("/screen/{secret}/input", status_code=204, max_body_size=8192)
        async def send_input(secret: str, event: ScreenInput, request: Request) -> Response:
            device = self.find(secret)
            if not device.image or not device.image.input:
                raise HTTPException(403, "Input is off for this screen")
            await self.renderer.input(device.id, device.image, request.scope["server"], event)
            return Response(status_code=204)

        def address(request: Request) -> str:
            """The address other devices can use, even when Admin is open on localhost."""
            def loopback(host):
                try:
                    return host == "localhost" or ip_address(host).is_loopback
                except ValueError:
                    return False

            # Docker forwards localhost from another address, and cannot tell its host's. Admin then asks for it.
            if not loopback(request.url.hostname) or not loopback(request.client.host if request.client else ""):
                return str(request.base_url).rstrip("/")
            return f"http://{cast.local_address()}:{request.scope['server'][1]}"

        def link(request: Request, path: str) -> dict:
            return {"url": address(request) + path}

        @admin.get("/screens")
        async def describe(request: Request):
            url = address(request)
            return {"available": self.renderer.available, "reason": None if self.renderer.available else MISSING,
                    "url": url, "qr": segno.make_qr(url).svg_data_uri(scale=4, border=3)}

        @admin.get("/screens/cast")
        async def search():
            self.found = {item.id: item for item in await cast.discover()}
            used = {d.cast.id: d.id for d in access.devices.values() if d.cast}
            return [{"id": item.id, "name": item.name, "model": item.model, "viewer": used.get(item.id)}
                    for item in self.found.values()]

        @admin.post("/screens", status_code=201)
        async def create(body: NewScreen, request: Request):
            if not access.REQUIRED:
                raise HTTPException(409, "Image screens need viewer approval turned on")
            if not self.renderer.available:
                raise HTTPException(501, MISSING)
            target = None
            if body.cast:
                target = self.found.get(body.cast)
                if not target:
                    raise HTTPException(404, "Device unavailable. Search again")
                if any(d.cast and d.cast.id == target.id for d in access.devices.values()):
                    raise HTTPException(409, "This device is already a viewer")
            viewer = secrets.token_hex(12)
            access.validate_name(body.name, viewer)
            now = datetime.now(UTC)
            label = target.model or "Google Cast" if target else f"Image link · {body.image.width}×{body.image.height}"
            device = Device(id=viewer, name=body.name, credential_hash="", browser=label, paired_at=now, last_seen=now,
                            image=body.image, cast=target)
            path = self.renew(device)
            device = access.devices[viewer]
            self.rename(device)
            result = {"id": viewer, "name": device.name}
            if not target:
                return {**result, **link(request, path)}
            try:
                await self.show(device, request.scope["server"])
            except HTTPException as exc:
                # Keep the viewer. "Show Portal" tries again.
                return {**result, "error": exc.detail}
            return result

        def saved(id: str) -> Device:
            device = access.devices.get(id)
            if not device or not device.image:
                raise HTTPException(404, "Screen unavailable")
            return device

        @admin.post("/screens/{id}/link")
        async def new_link(id: str, request: Request):
            device = saved(id)
            if device.cast:
                raise HTTPException(409, "Use Show Portal for a Cast device")
            return link(request, self.renew(device))

        @admin.post("/screens/{id}/show")
        async def show(id: str, request: Request):
            device = saved(id)
            if not device.cast:
                raise HTTPException(409, "This screen is not a Cast device")
            await self.show(device, request.scope["server"])
            return {"ok": True}

        app.include_router(router)
        app.include_router(admin)
