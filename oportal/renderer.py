"""Draw screens as pictures for devices without a browser.

Chromium opens Portal as an ordinary paired viewer, so state, stores and overlays need no second implementation.
"""

import asyncio
import base64
import hashlib
import json
import logging
import os
import secrets
import shutil
import sys
import tempfile
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from ipaddress import IPv6Address, ip_address
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException

from . import access
from .env import DATA_DIR

log = logging.getLogger("uvicorn.error")

MAX_PAGES = 8
PAGE_IDLE = 120
MAX_REPLY = 64 * 1024 * 1024
ALLOW_PRIVATE = os.getenv("PORTAL_SCREENS_ALLOW_PRIVATE", "false").lower() in {"1", "true", "on", "yes"}
# The Docker image starts Chromium as a different user, which cannot read Portal's data or keys.
ISOLATED = os.getenv("PORTAL_CHROMIUM_ISOLATED") == "1"
MISSING = "This Portal cannot draw image screens. Use the :chromium Docker image, or install Chrome or Chromium on the server."

# Chromium expects its pipe on descriptors 3 and 4. Move ours there, then become Chromium.
EXEC = """import fcntl, os, sys
r, w = (fcntl.fcntl(int(fd), fcntl.F_DUPFD, 10) for fd in sys.argv[1:3])
os.dup2(r, 3)
os.dup2(w, 4)
os.closerange(5, 256)
os.execv(sys.argv[3], sys.argv[3:])
"""


def find_chromium() -> str | None:
    if sys.platform == "win32":
        return None
    if configured := os.getenv("PORTAL_CHROMIUM"):
        return configured
    for name in ("chromium-headless-shell", "chromium", "chromium-browser", "google-chrome-stable", "google-chrome"):
        if path := shutil.which(name):
            return path
    for app in ("Google Chrome", "Chromium"):
        path = Path(f"/Applications/{app}.app/Contents/MacOS/{app}")
        if path.is_file():
            return str(path)
    return None


CHROMIUM = find_chromium()


async def pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    with suppress(OSError):
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()


class Gateway:
    """Chromium's only route to the network: this Portal, and public addresses.

    Agents write these pages, and here they run on the server. Without this they could reach its private services.
    """

    def __init__(self):
        self.server: asyncio.Server | None = None
        self.portal: tuple[str, int] = ("127.0.0.1", 8000)

    async def start(self) -> int:
        if not self.server:
            self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        return self.server.sockets[0].getsockname()[1]

    def stop(self):
        if self.server:
            self.server.close()
            self.server = None

    async def connect(self, host: str, port: int):
        if (host, port) == ("127.0.0.1", self.portal[1]):
            return await asyncio.open_connection(*self.portal)
        loop = asyncio.get_running_loop()
        addresses = [ip_address(info[4][0]) for info in await loop.getaddrinfo(host, port, type=1)]
        for address in addresses:
            plain = address.ipv4_mapped if isinstance(address, IPv6Address) and address.ipv4_mapped else address
            private = plain.is_private and not (plain.is_loopback or plain.is_link_local or plain.is_unspecified)
            if (not plain.is_global or plain.is_multicast or plain.is_reserved) and not (ALLOW_PRIVATE and private):
                raise PermissionError("Private address")
        # Connect to the checked address, so the name cannot resolve differently.
        return await asyncio.open_connection(str(addresses[0]), port)

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            async with asyncio.timeout(20):
                head = await reader.readuntil(b"\r\n\r\n")
                first, *headers = head[:-4].split(b"\r\n")
                method, target, version = first.decode("latin-1").split(" ")
                if method == "CONNECT":
                    host, _, port = target.rpartition(":")
                    upstream = await self.connect(host.strip("[]"), int(port))
                    writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
                else:
                    url = urlsplit(target)
                    if url.scheme != "http" or not url.hostname:
                        raise ValueError("Expected an absolute HTTP URL")
                    upstream = await self.connect(url.hostname, url.port or 80)
                    path = (url.path or "/") + ("?" + url.query if url.query else "")
                    kept = [h for h in headers if h.split(b":")[0].strip().lower() not in (b"connection", b"proxy-connection")]
                    # One request per connection keeps every request subject to the check above.
                    upstream[1].write(b"\r\n".join([f"{method} {path} {version}".encode("latin-1"), *kept,
                                                    b"Connection: close", b"", b""]))
            # Either side closing ends both, so a closed page also ends its event stream.
            pumps = [asyncio.create_task(pump(reader, upstream[1])), asyncio.create_task(pump(upstream[0], writer))]
            try:
                await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for task in pumps:
                    task.cancel()
                upstream[1].close()
        except (OSError, ValueError, TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError) as exc:
            # No reply at all, so the page sees a network error and not an empty success.
            log.debug("Image renderer request failed: %s", exc)
        finally:
            writer.close()


@dataclass
class Page:
    viewer: str
    settings: access.ImageSettings
    credential: str
    context: str = ""
    session: str = ""
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    opened: bool = False
    used: float = field(default_factory=time.monotonic)
    # The latest picture in each format, with its tag and time.
    pictures: dict[str, tuple[bytes, str, float]] = field(default_factory=dict)


class Renderer:
    def __init__(self, connected: Callable[[str], bool]):
        self.connected = connected
        self.gateway = Gateway()
        self.process: asyncio.subprocess.Process | None = None
        self.profile: tempfile.TemporaryDirectory | None = None
        self.writer: asyncio.WriteTransport | None = None
        self.tasks: set[asyncio.Task] = set()
        self.replies: dict[int, asyncio.Future] = {}
        self.pages: dict[str, Page] = {}
        self.starting = asyncio.Lock()
        self.sequence = 0
        self.sandbox = True

    @property
    def available(self) -> bool:
        return CHROMIUM is not None

    def spawn(self, coroutine):
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    # Browser process

    async def start(self):
        async with self.starting:
            if self.process and self.process.returncode is None and self.writer:
                return
            if not CHROMIUM:
                raise HTTPException(501, MISSING)
            await self.stop_browser()
            if ISOLATED:
                self.protect_data()
            try:
                await self.launch()
            except (OSError, TimeoutError, ConnectionError):
                await self.stop_browser()
                if not ISOLATED or not self.sandbox:
                    raise HTTPException(503, "Chromium could not start") from None
                # Docker's default profile blocks Chromium's sandbox. The separate user still protects Portal.
                self.sandbox = False
                try:
                    await self.launch()
                except (OSError, TimeoutError, ConnectionError):
                    await self.stop_browser()
                    self.sandbox = True
                    raise HTTPException(503, "Chromium could not start. Check that the container allows setuid programs") from None
            self.spawn(self.expire())

    def protect_data(self):
        with suppress(OSError):
            DATA_DIR.chmod(0o700)
        if DATA_DIR.stat().st_mode & 0o007:
            log.warning("%s is readable by other users, including the image renderer. Set its mode to 700.", DATA_DIR)

    async def launch(self):
        assert CHROMIUM
        port = await self.gateway.start()
        args = [
            CHROMIUM, "--headless", "--remote-debugging-pipe", "--no-first-run", "--no-default-browser-check",
            "--disable-gpu", "--disable-dev-shm-usage", "--disable-extensions", "--disable-sync", "--mute-audio",
            "--disable-background-networking", "--disable-component-update", "--disable-breakpad",
            "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
            "--disable-backgrounding-occluded-windows", "--hide-scrollbars",
            "--use-mock-keychain", "--enable-features=IsolateSandboxedIframes",
            f"--proxy-server=http://127.0.0.1:{port}", "--proxy-bypass-list=<-loopback>",
            "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        ]
        if not self.sandbox:
            args.append("--no-sandbox")
        if not ISOLATED:
            self.profile = tempfile.TemporaryDirectory(prefix="portal-", ignore_cleanup_errors=True)
            args.append(f"--user-data-dir={self.profile.name}")
        args.append("about:blank")

        loop = asyncio.get_running_loop()
        commands, send = os.pipe()
        receive, events = os.pipe()
        try:
            # A short environment keeps Portal's keys away from Chromium.
            self.process = await asyncio.create_subprocess_exec(
                sys.executable, "-I", "-c", EXEC, str(commands), str(events), *args, pass_fds=(commands, events),
                env={"PATH": os.defpath, "HOME": self.profile.name if self.profile else "/tmp", "LANG": "C.UTF-8"},
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        except BaseException:
            os.close(send)
            os.close(receive)
            raise
        finally:
            os.close(commands)
            os.close(events)
        self.writer, _ = await loop.connect_write_pipe(asyncio.BaseProtocol, os.fdopen(send, "wb", 0))
        reader = asyncio.StreamReader(limit=MAX_REPLY)
        await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), os.fdopen(receive, "rb", 0))
        self.spawn(self.listen(reader, self.writer))
        await self.send("Browser.getVersion", timeout=20)

    async def listen(self, reader: asyncio.StreamReader, writer: asyncio.WriteTransport):
        try:
            while True:
                message = json.loads((await reader.readuntil(b"\0"))[:-1])
                if reply := self.replies.get(message.get("id", 0)):
                    if not reply.done():
                        reply.set_result(message)
                elif message.get("method") == "Target.attachedToTarget":
                    self.spawn(self.adopt(message))
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, OSError, ValueError):
            pass
        finally:
            if self.writer is writer:
                self.writer = None
                for page in list(self.pages.values()):
                    self.forget(page)
                for reply in self.replies.values():
                    if not reply.done():
                        reply.set_exception(ConnectionError("Chromium stopped"))

    async def send(self, method: str, params: dict | None = None, session: str | None = None, timeout: float = 15) -> dict:
        if not self.writer:
            raise ConnectionError("Chromium stopped")
        self.sequence += 1
        key = self.sequence
        self.replies[key] = reply = asyncio.get_running_loop().create_future()
        try:
            self.writer.write(json.dumps({"id": key, "method": method, "params": params or {},
                                          **({"sessionId": session} if session else {})}).encode() + b"\0")
            message = await asyncio.wait_for(reply, timeout)
        finally:
            del self.replies[key]
        if "error" in message:
            raise ConnectionError(message["error"].get("message", method))
        return message["result"]

    async def stop_browser(self):
        for page in list(self.pages.values()):
            self.forget(page)
        process, self.process = self.process, None
        # Closing its pipe ends Chromium, even when it belongs to another user.
        if self.writer:
            self.writer.close()
            self.writer = None
        if process and process.returncode is None:
            try:
                await asyncio.wait_for(process.wait(), 5)
            except TimeoutError:
                with suppress(ProcessLookupError, PermissionError):
                    process.kill()
        if self.profile:
            self.profile.cleanup()
            self.profile = None

    async def stop(self):
        for task in list(self.tasks):
            task.cancel()
        await self.stop_browser()
        self.gateway.stop()

    async def expire(self):
        while self.writer:
            await asyncio.sleep(10)
            now = time.monotonic()
            for page in list(self.pages.values()):
                if now - page.used > PAGE_IDLE:
                    await self.close(page.viewer)
            if not self.pages:
                async with self.starting:
                    if not self.pages:
                        await self.stop_browser()
                        return

    # Pages

    async def emulate(self, session: str, settings: access.ImageSettings):
        await self.send("Emulation.setEmulatedMedia", {"features": [
            {"name": "prefers-color-scheme", "value": settings.theme},
            {"name": "prefers-reduced-motion", "value": "reduce"},
        ]}, session)
        if settings.timezone:
            with suppress(ConnectionError):  # An unknown zone falls back to the server's.
                await self.send("Emulation.setTimezoneOverride", {"timezoneId": settings.timezone}, session)
        if settings.input:
            await self.send("Page.enable", session=session)
            await self.send("Page.addScriptToEvaluateOnNewDocument", {
                "source": ARROWS, "worldName": "portal", "runImmediately": True}, session)
        await self.send("Target.setAutoAttach", {"autoAttach": True, "waitForDebuggerOnStart": True, "flatten": True}, session)

    async def adopt(self, message: dict):
        """Sandboxed applications run in their own process. Give them the same theme and time zone."""
        parent, child = message.get("sessionId"), message["params"]["sessionId"]
        page = next((p for p in self.pages.values() if p.session and p.session == parent), None)
        with suppress(ConnectionError, TimeoutError):
            try:
                if page and message["params"]["targetInfo"]["type"] == "iframe":
                    await self.emulate(child, page.settings)
            finally:
                if parent:
                    await self.send("Runtime.runIfWaitingForDebugger", session=child)

    def forget(self, page: Page):
        if self.pages.get(page.viewer) is page:
            del self.pages[page.viewer]
        access.renderers.pop(page.credential, None)

    async def close(self, viewer: str):
        if page := self.pages.get(viewer):
            self.forget(page)
            if page.context:
                with suppress(ConnectionError, TimeoutError):
                    await self.send("Target.disposeBrowserContext", {"browserContextId": page.context})

    async def open(self, page: Page):
        settings = page.settings
        token = secrets.token_urlsafe(32)
        page.credential = access.digest(token)
        access.renderers[page.credential] = page.viewer
        origin = f"http://127.0.0.1:{self.gateway.portal[1]}"
        page.context = (await self.send("Target.createBrowserContext"))["browserContextId"]
        await self.send("Storage.setCookies", {"browserContextId": page.context, "cookies": [{
            "name": f"portal_local_{self.gateway.portal[1]}", "value": token, "url": origin,
            "httpOnly": True, "sameSite": "Strict",
        }]})
        target = (await self.send("Target.createTarget", {
            "url": "about:blank", "browserContextId": page.context}))["targetId"]
        page.session = (await self.send("Target.attachToTarget", {"targetId": target, "flatten": True}))["sessionId"]
        await self.send("Emulation.setDeviceMetricsOverride", {
            "width": settings.width, "height": settings.height, "deviceScaleFactor": 1, "mobile": False,
        }, page.session)
        await self.send("Emulation.setFocusEmulationEnabled", {"enabled": True}, page.session)
        await self.emulate(page.session, settings)
        await self.send("Page.navigate", {"url": origin + "/?image"}, page.session)
        async with asyncio.timeout(15):
            while not self.connected(page.viewer):
                await asyncio.sleep(0.05)
        page.opened = True

    async def page(self, viewer: str, settings: access.ImageSettings, server: tuple[str, int]) -> Page:
        page = self.pages.get(viewer)
        if page and page.settings == settings:
            page.used = time.monotonic()
            return page
        await self.close(viewer)
        self.gateway.portal = server
        await self.start()
        if viewer not in self.pages:
            if len(self.pages) >= MAX_PAGES:
                oldest = min(self.pages.values(), key=lambda p: p.used)
                if time.monotonic() - oldest.used < 15:
                    raise HTTPException(503, "Too many image screens are active", headers={"Retry-After": "30"})
                await self.close(oldest.viewer)
            self.pages[viewer] = Page(viewer, settings, "")
        return self.pages[viewer]

    async def shoot(self, page: Page, format: str) -> bytes:
        options = {"format": "png"} if format == "png" else {"format": "jpeg", "quality": 85}
        return base64.b64decode((await self.send("Page.captureScreenshot", options, page.session))["data"])

    async def picture(self, viewer: str, settings: access.ImageSettings, server: tuple[str, int], format: str) -> tuple[bytes, str]:
        """Return the current picture and its tag. Requests within half a second share one."""
        page = await self.page(viewer, settings, server)
        try:
            async with page.lock:
                fresh = not page.opened
                if fresh:
                    await self.open(page)
                previous = page.pictures.get(format)
                if previous and time.monotonic() - previous[2] < 0.5:
                    return previous[:2]
                data = await self.shoot(page, format)
                # A new screen may still be loading. Prefer a picture that has settled.
                for _ in range(8 if fresh else 2):
                    if previous and data == previous[0]:
                        break
                    await asyncio.sleep(0.3)
                    latest = await self.shoot(page, format)
                    settled, data = latest == data, latest
                    if settled:
                        break
                page.used = time.monotonic()
                tag = hashlib.sha256(data).hexdigest()[:32]
                page.pictures[format] = (data, tag, page.used)
                return data, tag
        except (ConnectionError, TimeoutError):
            await self.close(viewer)
            raise HTTPException(503, "The screen could not be drawn. Try again", headers={"Retry-After": "5"}) from None

    async def input(self, viewer: str, settings: access.ImageSettings, server: tuple[str, int], event: "access.ScreenInput"):
        page = await self.page(viewer, settings, server)
        try:
            async with page.lock:
                if not page.opened:
                    await self.open(page)
                if event.type == "pointer":
                    point = {"x": event.x * settings.width, "y": event.y * settings.height}
                    for kind in ("mousePressed", "mouseReleased"):
                        await self.send("Input.dispatchMouseEvent", {
                            "type": kind, **point, "button": "left", "clickCount": 1}, page.session)
                elif event.type == "text":
                    await self.send("Input.insertText", {"text": event.text}, page.session)
                else:
                    # Keys go to the application, which only has focus after a click or this call.
                    await self.send("Runtime.evaluate", {
                        "expression": "document.activeElement?.tagName === 'IFRAME' || document.querySelector('iframe:not([inert])')?.focus()"
                    }, page.session)
                    code = KEYS[event.key]
                    key = {"key": event.key, "code": event.key, "windowsVirtualKeyCode": code}
                    text = {"text": "\r"} if event.key == "Enter" else {}
                    await self.send("Input.dispatchKeyEvent", {"type": "keyDown", **key, **text}, page.session)
                    await self.send("Input.dispatchKeyEvent", {"type": "keyUp", **key}, page.session)
                page.pictures.clear()
        except (ConnectionError, TimeoutError):
            await self.close(viewer)
            raise HTTPException(503, "The screen did not respond. Try again") from None


# Move focus to the nearest control in the arrow's direction, unless the application handles the key.
ARROWS = """globalThis.portalArrows ??= (addEventListener('keydown', event => setTimeout(() => {
  const step = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[event.key];
  const from = document.activeElement;
  if (!step || event.defaultPrevented || from?.matches('input:not([type=button],[type=checkbox],[type=submit]),textarea,select,[contenteditable]')) return;
  const start = from && from !== document.body && from.getBoundingClientRect();
  let best, least = Infinity;
  for (const item of document.querySelectorAll('a[href],button,input,select,textarea,[tabindex]')) {
    const box = item.getBoundingClientRect();
    if (item === from || item.disabled || item.tabIndex < 0 || !box.width || !box.height || getComputedStyle(item).visibility !== 'visible') continue;
    if (!start) { best = item; break; }
    const x = box.x + box.width / 2 - start.x - start.width / 2, y = box.y + box.height / 2 - start.y - start.height / 2;
    const along = x * step[0] + y * step[1], across = Math.abs(x * step[1]) + Math.abs(y * step[0]);
    if (along > 1 && along + across * 3 < least) { best = item; least = along + across * 3; }
  }
  if (best) best.focus();
  else scrollBy(step[0] * innerWidth / 2, step[1] * innerHeight / 2);
})), true)"""

KEYS = {"ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40, "Enter": 13, "Escape": 27, "Tab": 9,
        "Backspace": 8}
