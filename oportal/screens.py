"""A broadcast library and independent device libraries, each with one live selection."""

import asyncio
import logging
import os
import re
import tempfile
import time
from datetime import datetime
from html import unescape
from pathlib import Path
from typing import Annotated
from urllib.parse import unquote

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator

from .models.stores import Attachment

LIMIT = int(os.getenv("PORTAL_HISTORY_LIMIT", "50"))
if LIMIT < 1:
    raise RuntimeError("PORTAL_HISTORY_LIMIT must be positive")

HTML = Annotated[str, Field(pattern=r"\S", description="Non-blank HTML rendered in a sandbox.")]


class ScreenContent(BaseModel, extra="forbid"):
    """Show HTML until replaced or expired, or clear the screen."""

    content: HTML | None = Field(description="HTML to show, or null to clear the targeted layer.")
    duration: float | None = Field(
        default=None, gt=0, strict=True, allow_inf_nan=False,
        description="Seconds until expiry. Omit to keep a screen until replaced. Overlays default to 10 seconds."
    )

    @model_validator(mode="before")
    @classmethod
    def accept_html(cls, data: object) -> object:
        if isinstance(data, bytes):
            try:
                return {"content": data.decode()}
            except UnicodeDecodeError:
                raise HTTPException(400, "Expected UTF-8 HTML")
        return data

    @model_validator(mode="after")
    def validate_duration(self) -> "ScreenContent":
        if self.content is None and self.duration is not None:
            raise ValueError("Omit duration when clearing")
        return self


ScreenTitle = Annotated[str, Field(pattern=r"\S", max_length=120, description="Name in the saved screens list.")]


class SavedScreen(ScreenContent):
    """HTML saved in history without changing the live screen."""
    content: HTML
    title: ScreenTitle | None = Field(default=None, description="Saved name. Defaults to the HTML title or heading.")


class RenameRequest(BaseModel, extra="forbid"):
    title: ScreenTitle


class HistoryEntry(BaseModel):
    id: int = Field(description="Revision ID for retrieving the full HTML.")
    created_at: datetime = Field(description="When the screen was posted, in UTC.")
    preview: str = Field(description="First 120 characters of the HTML.")
    title: str | None = Field(description="Saved name, or a title derived from the HTML when available.")
    live: bool = Field(default=False, description="Whether this revision is on screen.")


def history_entry(revision: int, created_at: float, data: SavedScreen) -> HistoryEntry:
    content = data.content
    match = re.search(r"<title\b[^>]*>([^<]+)", content, re.I) or re.search(r"<h1\b[^>]*>([^<]+)", content, re.I)
    title = unescape(match[1] if match else content.partition("<")[0]).strip()[:120]
    return HistoryEntry(id=revision, created_at=created_at, preview=content[:120], title=data.title or title or None)


def linked_files(content: str | None) -> set[str]:
    return {unquote(path) for path in re.findall(r"""/files/([^/?"'`#<>()\r\n]+)""", content or "")}


class Selection(BaseModel):
    owner: str | None = None
    name: str = ""
    # Inheriting devices can have their own state for the broadcast HTML.
    inherit: bool = False
    revision: int | None = None
    expires_at: float | None = None
    state: dict | None = None
    # Kept apart from saved HTML, so reopening a revision never restores access.
    stores: dict[str, Attachment] = Field(default_factory=dict)


class Display:
    def __init__(self, directory: Path | None, device: str | None = None):
        self.directory = directory
        self.device = device
        self.saved = False
        self.files: set[str] = set()
        self.client: str | None = None
        self.history: dict[int, HistoryEntry] = {}
        self.memory: dict[int, SavedScreen] = {}
        self.selection = Selection(inherit=bool(device))
        self.content: str | None = None
        self.timer: asyncio.TimerHandle | None = None
        # Changes to a device without a screen, which has no connection to count them.
        self.revision = 0
        self.updated_at: datetime | None = None
        self.allowance = 20.0
        self.last_update = time.monotonic()

    def limit(self):
        now = time.monotonic()
        self.allowance = min(20, self.allowance + (now - self.last_update) * 10)
        self.last_update = now
        if self.allowance < 1:
            raise HTTPException(429, "Too many state updates")
        self.allowance -= 1

    def restore(self):
        folder = self.directory
        if not folder:
            return
        if folder.is_symlink():
            raise RuntimeError("History directory cannot be a symlink")
        folder.mkdir(mode=0o700, exist_ok=True)
        for path in folder.glob("*.json"):
            if not re.fullmatch(r"[1-9][0-9]*", path.stem) or path.is_symlink() or not path.is_file():
                continue
            try:
                saved = SavedScreen.model_validate_json(path.read_bytes())
                key = int(path.stem)
                self.history[key] = history_entry(key, path.stat().st_mtime, saved)
            except (OSError, ValueError):
                logging.warning("Skipping unreadable screen %s", path)
        self.saved = bool(self.history)
        pointer = folder / "current"
        if not pointer.is_file() or pointer.is_symlink():
            return
        try:
            raw = pointer.read_text().strip()
            if raw.isdigit():  # Original broadcast pointer used its mtime as the start time.
                duration = self.read(int(raw)).duration
                self.selection = Selection(revision=int(raw), expires_at=pointer.stat().st_mtime + duration if duration else None)
            else:
                self.selection = Selection.model_validate_json(raw)
            self.saved = True
            if self.selection.revision is not None:
                self.content = self.read(self.selection.revision).content
                self.files = linked_files(self.content)
        except (OSError, ValueError, HTTPException):
            logging.warning("Could not restore screen from %s", pointer)
            self.selection = Selection(name=self.selection.name)

    def write(self, filename: str, value: BaseModel, created: float | None = None):
        folder = self.directory
        if not folder:
            return
        if folder.is_symlink():
            raise RuntimeError("History directory cannot be a symlink")
        folder.mkdir(mode=0o700, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            path = Path(tmp) / filename
            path.touch(mode=0o600)
            path.write_text(value.model_dump_json(exclude_none=True), encoding="utf-8")
            if created is not None:
                os.utime(path, (created, created))
            path.replace(folder / filename)

    def persist(self):
        selection = self.selection
        if selection.revision is None and not selection.inherit and self.content is not None:
            # A deleted live revision and its input are only valid until restart.
            selection = Selection(name=selection.name)
        self.write("current", selection)
        self.saved = True

    def select(self, revision: int | None = None, screen: ScreenContent | None = None, *, inherit: bool = False, owner: str | None = None,
               stores: dict[str, Attachment] | None = None):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        self.content = screen.content if screen else None
        self.files = linked_files(self.content)
        self.selection = Selection(name=self.selection.name, inherit=inherit, revision=revision, owner=owner, stores=stores or {},
                                   expires_at=time.time() + screen.duration if screen and screen.duration else None)
        self.persist()

    def entries(self) -> list[HistoryEntry]:
        return [self.history[k].model_copy(update={"live": k == self.selection.revision})
                for k in sorted(self.history, reverse=True)]

    def read(self, key: int) -> SavedScreen:
        if key not in self.history:
            raise HTTPException(404, "Revision not found")
        if not self.directory:
            return self.memory[key]
        path = self.directory / f"{key}.json"
        if self.directory.is_symlink() or path.is_symlink() or not path.is_file():
            raise HTTPException(404, "Revision not found")
        try:
            return SavedScreen.model_validate_json(path.read_bytes())
        except (OSError, ValueError):
            raise HTTPException(500, "Could not read revision")

    def store(self, key: int, saved: SavedScreen, created: float):
        if self.directory:
            self.write(f"{key}.json", saved, created)
        else:
            self.memory[key] = saved
        self.history[key] = history_entry(key, created, saved)

    def save(self, saved: SavedScreen, *, publish: bool, owner: str | None = None,
             stores: dict[str, Attachment] | None = None) -> HistoryEntry:
        live = self.selection.revision
        if not publish and LIMIT == 1 and live in self.history:
            raise HTTPException(409, "History needs room for both the live screen and a saved version")
        key = max(time.time_ns() // 1000, max(self.history, default=0) + 1)
        self.store(key, saved, time.time())
        if publish:
            self.select(key, saved, owner=owner, stores=stores)
        elif self.device:
            self.persist()
        while len(self.history) > LIMIT:
            self.remove(min(k for k in self.history if k != self.selection.revision))
        return self.history[key]

    def remove(self, key: int):
        if key not in self.history:
            raise HTTPException(404, "Revision not found")
        if key == self.selection.revision:
            # Keep displaying the running page, but never restore a deleted revision.
            self.selection.revision = None
            self.persist()
        if self.directory:
            if self.directory.is_symlink():
                raise RuntimeError("History directory cannot be a symlink")
            (self.directory / f"{key}.json").unlink(missing_ok=True)
        else:
            del self.memory[key]
        del self.history[key]
