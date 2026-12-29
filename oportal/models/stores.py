"""Shared JSON objects that agents and screens read and write."""

import asyncio
import json
import re
import secrets
import time
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator
from sqlalchemy import JSON, BigInteger, Column, Text, delete, select, update

from ..env import MAX_STORE_MIB
from ..events import store_events
from ..internal.db import Base, get_async_db, uninterrupted
from ..viewer import merge_patch


class Store(Base):
    __tablename__ = "store"

    id = Column(Text, primary_key=True)
    name = Column(Text, nullable=False)
    data = Column(JSON, nullable=False)
    rev = Column(BigInteger, nullable=False)  # counts writes
    updated_by = Column(Text, nullable=False)  # agent, admin, key:<id> or viewer:<id>
    updated_at = Column(BigInteger, nullable=False)  # epoch nanoseconds
    created_at = Column(BigInteger, nullable=False)


# Models

Permission = Literal["read", "write"]
Revision = Annotated[str, Field(pattern=r"^[0-9]{1,18}$")]
Alias = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")]
Timestamp = Annotated[datetime, BeforeValidator(
    lambda value: datetime.fromtimestamp(value / 1e9, UTC) if isinstance(value, int) else value)]


class StoreModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, coerce_numbers_to_str=True)

    id: str = Field(description="Stable ID. Names can change.")
    name: str
    rev: str = Field(description="Changes on every write.")
    updated_at: Timestamp
    updated_by: str = Field(description="agent, admin, key:<id> or viewer:<id>.")
    created_at: Timestamp


class StoreResponse(StoreModel):
    access: Permission


class StoreData(StoreModel):
    data: dict[str, Any]


# Forms


class Attachment(BaseModel, extra="forbid"):
    id: str = Field(min_length=1, max_length=64, description="Store ID or name.")
    access: Permission = "read"


Attachments = Annotated[dict[Alias, Attachment], Field(max_length=8)]


class StoreOperation(BaseModel, extra="forbid"):
    """One call from a running application. It names an attached alias, never a store."""

    store: Alias
    method: Literal["get", "update"]
    data: dict[str, Any] | None = None
    rev: Revision | None = None

    @model_validator(mode="after")
    def check_arguments(self):
        if (self.method == "update") != (self.data is not None):
            raise ValueError("Unexpected or missing data")
        return self


def measure(data: dict) -> int:
    """Accept only JSON that both databases can store. Return its size in bytes."""

    def check(value):
        if isinstance(value, str) and "\0" in value:
            raise ValueError
        if isinstance(value, dict):
            for key, item in value.items():
                check(key)
                check(item)
        elif isinstance(value, list):
            for item in value:
                check(item)

    try:
        check(data)
        return len(json.dumps(data, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode())
    except (ValueError, RecursionError):  # Includes lone surrogates and non-finite numbers.
        raise HTTPException(422, "Data contains unsupported JSON") from None


class StoresTable:
    def __init__(self):
        # Everything except the data, so access checks never wait for the database.
        self.records: dict[str, StoreModel] = {}
        self.editing = asyncio.Lock()

    async def load(self):
        columns = [getattr(Store, name) for name in StoreModel.model_fields]
        async with get_async_db() as db:
            for store in await db.execute(select(*columns)):
                self.records[store.id] = StoreModel.model_validate(store)

    def check_name(self, name: str, id: str | None = None):
        if re.fullmatch(r"[0-9a-f]{24}", name.casefold()) or any(
            s.name.casefold() == name.casefold() and s.id != id for s in self.records.values()
        ):
            raise HTTPException(409, "This store name is taken")

    @uninterrupted
    async def insert_new_store(self, name: str, data: dict, by: str) -> StoreModel:
        data = merge_patch({}, data)  # Drops nulls, as updates do.
        if measure(data) > MAX_STORE_MIB * 1024 * 1024:
            raise HTTPException(413, f"Store exceeds {MAX_STORE_MIB} MiB")
        async with self.editing, get_async_db() as db:
            self.check_name(name)
            now = time.time_ns()
            store = Store(id=secrets.token_hex(12), name=name, data=data, rev=0, updated_by=by,
                          updated_at=now, created_at=now)
            db.add(store)
            await db.commit()
            self.records[store.id] = StoreModel.model_validate(store)
            return self.records[store.id]

    @uninterrupted
    async def update_store_name_by_id(self, id: str, name: str) -> StoreModel:
        async with self.editing, get_async_db() as db:
            self.check_name(name, id)
            result = await db.execute(update(Store).where(Store.id == id).values(name=name))
            if not result.rowcount:
                raise HTTPException(404, "Store unavailable")
            await db.commit()
            self.records[id] = self.records[id].model_copy(update={"name": name})
            return self.records[id]

    @uninterrupted
    async def delete_store_by_id(self, id: str) -> None:
        async with self.editing, get_async_db() as db:
            result = await db.execute(delete(Store).where(Store.id == id))
            if not result.rowcount:
                raise HTTPException(404, "Store unavailable")
            await db.commit()
            self.records.pop(id, None)
            store_events.publish_data()

    @uninterrupted
    async def get_store_by_id(self, id: str) -> StoreData:
        async with get_async_db() as db:
            store = await db.get(Store, id)
            if not store:
                raise HTTPException(404, "Store unavailable")
            return StoreData.model_validate(store)

    @uninterrupted
    async def update_store_data_by_id(self, id: str, patch: dict, by: str, rev: str | None = None) -> StoreData:
        """Merge changes into a store. The last write wins unless rev is given."""
        measure(patch)
        async with get_async_db() as db:
            # Lock the row first, so simultaneous changes merge one after another.
            row = (await db.execute(update(Store).where(Store.id == id).values(rev=Store.rev + 1)
                                    .returning(Store.rev, Store.data))).first()
            if not row:
                raise HTTPException(404, "Store unavailable")
            if rev is not None and int(rev) != row.rev - 1:
                raise HTTPException(409, "Store changed. Read it again before retrying")
            data = merge_patch(row.data, patch)
            size = measure(data)
            # Always allow changes that free space.
            if size > MAX_STORE_MIB * 1024 * 1024 and size > measure(row.data):
                raise HTTPException(413, f"Store exceeds {MAX_STORE_MIB} MiB")
            # Write explicitly. Changing a loaded object would skip edits that compare equal, such as 1 to true.
            now = time.time_ns()
            await db.execute(update(Store).where(Store.id == id).values(data=data, updated_by=by, updated_at=now))
            await db.commit()
        record = self.records.get(id)
        if record and int(record.rev) < row.rev:
            self.records[id] = record = record.model_copy(update={
                "rev": str(row.rev), "updated_by": by, "updated_at": datetime.fromtimestamp(now / 1e9, UTC)})
        store_events.publish_data()
        if not record:
            raise HTTPException(404, "Store unavailable")
        return StoreData(**{**record.model_dump(), "rev": str(row.rev)}, data=data)


Stores = StoresTable()
