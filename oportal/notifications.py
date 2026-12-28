"""In-memory agent subscriptions and bounded, signed webhook delivery."""

import asyncio
import base64
import hmac
import json
import logging
import secrets
import time
from collections import deque
from collections.abc import AsyncIterator
from datetime import datetime
from urllib.parse import urlsplit

import httpx2
from fastapi.sse import ServerSentEvent
from pydantic import BaseModel, Field, SecretStr, TypeAdapter, ValidationError, field_validator


class Webhook(BaseModel, extra="forbid", strict=True):
    url: str
    secret: SecretStr
    viewer: str | None = Field(None, min_length=1, max_length=64)
    keys: list[str] = Field(default_factory=list)

    @field_validator("url")
    @classmethod
    def destination(cls, value):
        url = urlsplit(value)
        local = url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1")
        if (not url.hostname or url.username is not None or url.fragment or url.port == 0
                or (url.scheme != "https" and not local) or "\\" in value or any(c.isspace() for c in value)):
            raise ValueError("Expected HTTPS or loopback URL")
        httpx2.URL(value)
        return value

    @field_validator("secret")
    @classmethod
    def signing_key(cls, value):
        key = value.get_secret_value()
        if not key.startswith("whsec_") or not 24 <= len(base64.b64decode(key[6:], validate=True)) <= 64:
            raise ValueError("Expected a Standard Webhooks secret")
        return value


def configuration(raw: str) -> list[Webhook]:
    try:
        return TypeAdapter(list[Webhook]).validate_json(raw)
    except (ValidationError, httpx2.InvalidURL):
        # Validation errors can include raw signing credentials.
        raise RuntimeError("Invalid PORTAL_WEBHOOKS. Check webhook URLs, secrets and filters.") from None


def select(event: dict, viewer: str | None, keys: list[str]) -> dict | None:
    source = event["viewer"]
    if viewer and viewer.casefold() not in (source["id"], source["name"].casefold()):
        return None
    if not keys:
        return event
    changes = {key: event["changes"][key] for key in keys if key in event["changes"]}
    return {**event, "changes": changes} if changes else None


async def deliver(client: httpx2.AsyncClient, hook: Webhook, event: dict) -> bool:
    body = json.dumps(event, separators=(",", ":")).encode()
    key = base64.b64decode(hook.secret.get_secret_value()[6:])
    for delay in (0, 1, 2):
        if delay:
            await asyncio.sleep(delay)
        timestamp = str(int(time.time()))
        signed = f"{event['id']}.{timestamp}.".encode() + body
        signature = base64.b64encode(hmac.digest(key, signed, "sha256")).decode()
        headers = {
            "Content-Type": "application/json", "Webhook-Id": event["id"],
            "Webhook-Timestamp": timestamp, "Webhook-Signature": "v1," + signature,
        }
        try:
            async with asyncio.timeout(5):
                async with client.stream("POST", hook.url, headers=headers, content=body, follow_redirects=False) as response:
                    if 200 <= response.status_code < 300:
                        return True
                    if response.status_code < 500 and response.status_code not in (408, 429):
                        return False
        except (httpx2.HTTPError, TimeoutError):
            pass
    return False


async def worker(index: int, hook: Webhook, queue: asyncio.Queue):
    async with httpx2.AsyncClient(trust_env=False, timeout=5) as client:
        while True:
            event = await queue.get()
            try:
                client.cookies.clear()
                if not await deliver(client, hook, event):
                    logging.warning("Webhook %d failed for %s", index, event["id"])
            finally:
                queue.task_done()


class Notifications:
    def __init__(self, hooks: list[Webhook]):
        self.hooks = hooks
        self.recent: deque[dict] = deque(maxlen=128)
        self.wake = asyncio.Event()
        self.workers: list[asyncio.Task] = []
        self.queues: list[asyncio.Queue] = []
        self.closed = False

    def start(self):
        self.closed = False
        for index, hook in enumerate(self.hooks):
            queue = asyncio.Queue(maxsize=64)
            self.queues.append(queue)
            self.workers.append(asyncio.create_task(worker(index, hook, queue)))

    def close_streams(self):
        self.closed = True
        self.wake.set()

    async def stop(self):
        self.close_streams()
        for task in self.workers:
            task.cancel()
        await asyncio.gather(*self.workers, return_exceptions=True)
        self.workers.clear()
        self.queues.clear()
        self.recent.clear()
        self.wake = asyncio.Event()

    def publish(self, viewer, revision: int, timestamp: datetime, changes: dict):
        if not viewer or not changes or self.closed:
            return
        event = {
            "type": "statechange", "id": secrets.token_hex(16), "revision": revision,
            "timestamp": timestamp.isoformat(), "viewer": {"id": viewer.id, "name": viewer.name},
            "changes": changes,
        }
        self.recent.append(event)
        self.wake.set()
        self.wake = asyncio.Event()
        for index, queue in enumerate(self.queues):
            hook = self.hooks[index]
            if selected := select(event, hook.viewer, hook.keys):
                try:
                    queue.put_nowait(selected)
                except asyncio.QueueFull:
                    logging.warning("Webhook %d full, dropped %s", index, event["id"])

    def subscribe(self, viewer: str | None, keys: list[str], last_id: str | None) -> AsyncIterator[ServerSentEvent]:
        # Record the cursor before sending HTTP headers. Readers share one bounded replay buffer.
        cursor = last_id or (self.recent[-1]["id"] if self.recent else None)
        return self.stream(viewer, keys, cursor)

    async def stream(self, viewer, keys, cursor):
        while not self.closed:
            wake = self.wake
            batch = list(self.recent)
            if cursor:
                start = next((i + 1 for i, item in enumerate(batch) if item["id"] == cursor), None)
                if start is None:
                    cursor = batch[-1]["id"] if batch else None
                    yield ServerSentEvent(event="reset", id=cursor or "", data={"reason": "cursor expired"})
                    batch = []
                else:
                    batch = batch[start:]
            for event in batch:
                cursor = event["id"]
                if selected := select(event, viewer, keys):
                    yield ServerSentEvent(event="statechange", id=cursor, data=selected)
            await wake.wait()
