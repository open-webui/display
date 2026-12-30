"""Find Google Cast devices on the local network, and show pictures on them."""

import asyncio
import logging
import socket
import time
from collections.abc import Awaitable, Callable
from uuid import UUID

from fastapi import HTTPException

from .access import CastDevice

try:
    import pychromecast
    import zeroconf
except ImportError:
    pychromecast = None

log = logging.getLogger("uvicorn.error")

SEARCH_SECONDS = 4
# Reload an unchanged picture now and then, so the device does not consider the session idle.
KEEP_ALIVE = 240
# How long a device may drop off the network before Portal stops casting to it.
LOST = 30


def local_address(host: str = "192.0.2.1") -> str:
    """This server's address as seen from another device. Sends no packet."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect((host, 9))
            return route.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def find_casts(seconds: float) -> list[CastDevice]:
    if not pychromecast:
        return []
    zconf = zeroconf.Zeroconf()
    browser = pychromecast.discovery.CastBrowser(pychromecast.discovery.SimpleCastListener(), zconf)
    try:
        browser.start_discovery()
        time.sleep(seconds)
        return [CastDevice(id=str(info.uuid), name=info.friendly_name or "Chromecast", host=info.host,
                           port=info.port, model=info.model_name or "")
                for info in browser.devices.values() if info.cast_type == "cast"]
    finally:
        browser.stop_discovery()


async def discover() -> list[CastDevice]:
    try:
        found = await asyncio.to_thread(find_casts, SEARCH_SECONDS)
    except Exception as exc:
        log.warning("Cast search failed: %s", exc)
        return []
    return sorted(found, key=lambda device: device.name.casefold())


async def play(device: CastDevice, url: str, picture: Callable[[], Awaitable[str]], started: asyncio.Future):
    """Keep a Cast device on the latest picture until someone uses it for something else."""
    def fail(status: int, detail: str):
        if not started.done():
            started.set_exception(HTTPException(status, detail))

    if not pychromecast:
        fail(501, "Google Cast support is not installed. Use the :chromium Docker image or install oportal[cast]")
        return
    receiver = pychromecast.get_chromecast_from_host((device.host, device.port, UUID(device.id), device.model, device.name), timeout=8)
    session = None

    def connect():
        receiver.wait(timeout=10)

    def load(tag: str):
        receiver.media_controller.play_media(f"{url}?v={tag}", "image/jpeg", title="Portal")
        receiver.media_controller.block_until_active(timeout=10)
        return receiver.status.session_id if receiver.status else None

    try:
        await asyncio.to_thread(connect)
        clock = asyncio.get_running_loop().time
        last, loaded, seen = None, 0.0, clock()
        while True:
            if not receiver.socket_client.is_connected:
                if clock() - seen > LOST:
                    return
                await asyncio.sleep(2)
                continue
            seen = clock()
            # Someone opened another app, or went back to the home screen. Leave the device alone.
            if session and (not receiver.status or receiver.status.session_id != session):
                return
            try:
                tag = await picture()
            except HTTPException:
                tag = last  # Keep the last picture while the renderer recovers.
            if tag and (tag != last or clock() - loaded > KEEP_ALIVE):
                session = await asyncio.to_thread(load, tag)
                last, loaded = tag, clock()
                if not session:
                    fail(502, "The device did not start showing Portal")
                    return
                if not started.done():
                    started.set_result(None)
            await asyncio.sleep(2)
    except pychromecast.error.PyChromecastError as exc:
        log.warning("Casting to %s stopped: %s", device.name, type(exc).__name__)
        fail(502, "Could not reach the device. Check that it is on")
    finally:
        fail(502, "Casting stopped")
        # Disconnect without closing whatever it is showing now.
        receiver.disconnect(timeout=0)
