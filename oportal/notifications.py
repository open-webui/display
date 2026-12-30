"""In-memory agent subscriptions and bounded, signed webhook delivery."""

import asyncio
import base64
import hmac
import json
import logging
import re
import secrets
import time
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Annotated
from urllib.parse import urlsplit

import httpx2
from fastapi.sse import KEEPALIVE_COMMENT, ServerSentEvent, format_sse_event
from pydantic import AwareDatetime, BaseModel, BeforeValidator, Field, SecretStr, TypeAdapter, ValidationError, field_validator

from .viewer import DEVICE

if TYPE_CHECKING:
    from .access import Grant


def timestamp(value):
    # Pydantic also accepts Unix timestamps and dates. Require a zoned date-time on the wire.
    if isinstance(value, datetime):
        return value
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:[Zz]|[+-]\d{2}:\d{2})", value
    ):
        raise ValueError("Expected an RFC 3339 timestamp with a timezone")
    return value


Timestamp = Annotated[AwareDatetime, BeforeValidator(timestamp)]


@dataclass(frozen=True)
class EventFilter:
    device: str | None
    keys: list[str]
    start: datetime | None
    end: datetime | None
    grant: "Grant"

    def visible(self, events):
        return [e for e in events if self.grant.allows(e["device"]["id"])]

    def __post_init__(self):
        if self.start and self.end and self.end <= self.start:
            raise ValueError("end_time must be later than start_time")


class EventPage(BaseModel):
    events: list[dict] = Field(description="Matching state changes in publication order.")
    last_event_id: str | None = Field(description="Resume after this cursor with the same filters.")
    truncated: bool = Field(description="The requested history may extend beyond the replay buffer.")


class Webhook(BaseModel, extra="forbid", strict=True):
    url: str
    secret: SecretStr
    device: str | None = Field(None, validation_alias=DEVICE, min_length=1, max_length=64)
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


def select(event: dict, device: str | None, keys: list[str]) -> dict | None:
    source = event["device"]
    if device and device.casefold() not in (source["id"], source["name"].casefold()):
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


async def worker(index: int, hook: Webhook, queue: asyncio.Queue, deliveries: dict):
    async with httpx2.AsyncClient(trust_env=False, timeout=5) as client:
        while True:
            event = await queue.get()
            try:
                client.cookies.clear()
                delivery = asyncio.create_task(deliver(client, hook, event))
                deliveries[index] = (event["device"]["id"], delivery)
                if not await delivery:
                    logging.warning("Webhook %d failed for %s", index, event["id"])
            except asyncio.CancelledError:
                if asyncio.current_task().cancelling():
                    raise
            finally:
                deliveries.pop(index, None)
                queue.task_done()


class Notifications:
    def __init__(self, hooks: list[Webhook]):
        self.hooks = hooks
        self.recent: deque[dict] = deque(maxlen=128)
        self.evicted_at: datetime | None = None
        self.wake = asyncio.Event()
        self.workers: list[asyncio.Task] = []
        self.queues: list[asyncio.Queue] = []
        self.deliveries: dict[int, tuple[str, asyncio.Task]] = {}
        self.closed = False

    def start(self):
        self.closed = False
        for index, hook in enumerate(self.hooks):
            queue = asyncio.Queue(maxsize=64)
            self.queues.append(queue)
            self.workers.append(asyncio.create_task(worker(index, hook, queue, self.deliveries)))

    def forget(self, device_id: str):
        self.recent = deque((e for e in self.recent if e["device"]["id"] != device_id), maxlen=self.recent.maxlen)
        for queue in self.queues:
            for _ in range(queue.qsize()):
                event = queue.get_nowait()
                queue.task_done()
                if event["device"]["id"] != device_id:
                    queue.put_nowait(event)
        for owner, delivery in self.deliveries.values():
            if owner == device_id:
                delivery.cancel()
        self.wake.set()
        self.wake = asyncio.Event()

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
        self.evicted_at = None
        self.wake = asyncio.Event()

    def publish(self, device, revision: int, timestamp: datetime, changes: dict):
        if not device or not changes or self.closed:
            return
        source = {"id": device.id, "name": device.name}
        event = {
            "type": "statechange", "id": secrets.token_hex(16), "revision": revision,
            "timestamp": timestamp.isoformat(), "device": source,
            "viewer": source,  # The name up to 0.6, for existing webhooks.
            "changes": changes,
        }
        if len(self.recent) == self.recent.maxlen:
            self.evicted_at = datetime.fromisoformat(self.recent[0]["timestamp"])
        self.recent.append(event)
        self.wake.set()
        self.wake = asyncio.Event()
        for index, queue in enumerate(self.queues):
            hook = self.hooks[index]
            if selected := select(event, hook.device, hook.keys):
                try:
                    queue.put_nowait(selected)
                except asyncio.QueueFull:
                    logging.warning("Webhook %d full, dropped %s", index, event["id"])

    def read(self, filters: EventFilter, cursor: str | None = None) -> EventPage:
        batch = filters.visible(self.recent)
        truncated = self.evicted_at is not None and (filters.start is None or filters.start <= self.evicted_at)
        if cursor:
            offset = next((i + 1 for i, item in enumerate(batch) if item["id"] == cursor), None)
            truncated = offset is None
            if offset is None:
                cursor = None
            else:
                batch = batch[offset:]
        matches = []
        for event in batch:
            at = datetime.fromisoformat(event["timestamp"])
            if filters.end and at >= filters.end:
                continue
            # Advance past nonmatching keys and devices too, so quiet filters can keep up.
            cursor = event["id"]
            if filters.start and at < filters.start:
                continue
            if selected := select(event, filters.device, filters.keys):
                matches.append(selected)
        return EventPage(events=matches, last_event_id=cursor, truncated=truncated)

    def follow(self, filters: EventFilter, cursor: str | None) -> AsyncIterator[bytes]:
        # Take the first snapshot synchronously, before the response sends its headers.
        if not cursor and not filters.start and not filters.end and (visible := filters.visible(self.recent)):
            cursor = visible[-1]["id"]
        return self._follow(filters, self.read(filters, cursor), self.wake)

    async def _follow(self, filters: EventFilter, page: EventPage, wake: asyncio.Event) -> AsyncIterator[bytes]:
        while not self.closed and filters.grant.valid():
            if page.truncated:
                yield format_sse_event(event="reset", id="", data_str='{"reason":"history truncated"}')
            for event in page.events:
                if not filters.grant.valid():
                    return
                yield format_sse_event(event="statechange", id=event["id"], data_str=json.dumps(event))
            while not wake.is_set():
                timeout = 15.0
                if filters.end:
                    timeout = min(timeout, (filters.end - datetime.now(UTC)).total_seconds())
                    if timeout <= 0:
                        return
                try:
                    await asyncio.wait_for(wake.wait(), timeout)
                except TimeoutError:
                    if not filters.end or datetime.now(UTC) < filters.end:
                        yield KEEPALIVE_COMMENT
            if not filters.grant.valid():
                return
            wake = self.wake
            page = self.read(filters, page.last_event_id)

    def subscribe(self, filters: EventFilter, last_id: str | None) -> AsyncIterator[ServerSentEvent]:
        # Record the cursor before sending HTTP headers. Readers share one bounded replay buffer.
        visible = filters.visible(self.recent)
        cursor = last_id or (visible[-1]["id"] if visible else None)
        return self.stream(filters, cursor)

    async def stream(self, filters, cursor):
        while not self.closed and filters.grant.valid():
            wake = self.wake
            batch = filters.visible(self.recent)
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
                if not filters.grant.valid():
                    return
                if selected := select(event, filters.device, filters.keys):
                    yield ServerSentEvent(event="statechange", id=cursor, data=selected)
            await wake.wait()
