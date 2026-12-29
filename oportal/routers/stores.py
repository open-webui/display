"""Read, write and manage shared stores."""

import asyncio
import logging
import time
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response
from fastapi import Path as PathParam
from fastapi.responses import JSONResponse
from pydantic import Field
from sqlalchemy.exc import SQLAlchemyError

from .. import access
from ..access import Caller, Grant, Label, verify_admin
from ..env import MAX_STORE_MIB
from ..events import store_events
from ..models.stores import Attachment, Attachments, Revision, StoreModel, StoreResponse, Stores
from ..screens import Display
from ..utils import Success, no_store
from ..viewer import Layer

log = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(no_store)])
admin = APIRouter(prefix="/admin/stores", dependencies=[Depends(no_store), Depends(verify_admin)], include_in_schema=False)


async def database_error(_: Request, exc: SQLAlchemyError) -> JSONResponse:
    log.error("Database request failed: %s", type(exc).__name__)
    return JSONResponse({"detail": "Store database unavailable"}, 503)


StoreRef = Annotated[str, PathParam(min_length=1, max_length=64, description="Store ID or name.")]


class StoreCreate(Label):
    # A plain dict, because Label would trim the names of its keys.
    data: dict = Field(default_factory=dict, description="Starting contents, as one JSON object.",
                                 examples=[{"milk": {"qty": 2}}])


class StoreUpdate(Success):
    rev: str = Field(description="The store's new revision.")


def find_store(grant: Grant, ref: str, *, write: bool = False) -> StoreResponse:
    key = ref.strip().casefold()
    store = Stores.records.get(key) or next((s for s in Stores.records.values() if s.name.casefold() == key), None)
    level = access.store_access(grant.id, store.id) if store else None
    if not level:
        raise HTTPException(404, "Store unavailable")
    if write and level != "write":
        raise HTTPException(403, f"This API key cannot write to {store.name}")
    return StoreResponse(**store.model_dump(), access=level)


def attachments(grant: Grant, display: Display, requested: Attachments | None) -> dict[str, Attachment]:
    """Resolve names once. A caller can only share access that its own key has."""
    # Broadcasts and open viewers have no single approved audience.
    if requested and (not access.REQUIRED or display.viewer not in access.devices):
        raise HTTPException(403, "Attach stores to one paired viewer")
    return {alias: Attachment(id=find_store(grant, item.id, write=item.access == "write").id, access=item.access)
            for alias, item in (requested or {}).items()}


def attached_store(layer: Layer, alias: str, *, write: bool = False) -> str | None:
    """Recheck the issuing key, so revoking it also stops applications it started."""
    item = layer.stores.get(alias)
    if not item or item.id not in Stores.records:
        return None
    level = access.store_access(layer.owner, item.id)
    if not level or (write and "read" in (item.access, level)):
        return None
    return item.id


def author(grant: Grant) -> str:
    return f"key:{grant.id}" if grant.id else grant.role


@router.get("/stores", operation_id="list_stores")
async def list_stores(grant: Caller) -> list[StoreResponse]:
    """List shared stores this key can use. Stores outlive screens and need no connected viewer."""
    return [StoreResponse(**s.model_dump(), access=level) for s in Stores.records.values()
            if (level := access.store_access(grant.id, s.id))]


@router.post("/stores", status_code=201, operation_id="create_store", max_body_size=(MAX_STORE_MIB + 1) * 1024 * 1024)
async def create_store(grant: Caller, body: StoreCreate) -> StoreResponse:
    """Create a shared store for one topic, such as Shopping. Call list_stores first and use an existing store
    if one fits. A taken name returns 409, even if this key cannot see that store."""
    if not access.can_create_stores(grant.id):
        raise HTTPException(403, "This API key cannot create stores")
    store = await Stores.insert_new_store(body.name, body.data, author(grant))
    store_events.publish_stores()
    return StoreResponse(**store.model_dump(), access="write")


@router.get("/stores/{store}", operation_id="get_store")
async def get_store(
    request: Request, response: Response, grant: Caller, store: StoreRef,
    key: Annotated[list[str] | None, Query(description="Read only these top-level keys. Use this for large stores.")] = None,
    since: Annotated[Revision | None, Query(description="Wait until the store's rev differs from this one.")] = None,
    timeout: Annotated[float, Query(ge=0, le=60, allow_inf_nan=False, description="Seconds to wait with since.")] = 30,
) -> dict[str, Any]:
    """Read a store as one JSON object. To follow changes, get rev from list_stores, read the store,
    then pass that rev as since. Returns the latest data on change or timeout."""
    target = find_store(grant, store).id
    deadline = time.monotonic() + timeout
    while since is not None:
        grant.check()
        wake = store_events.changed
        remaining = deadline - time.monotonic()
        if find_store(grant, target).rev != since or remaining <= 0:
            break
        if await request.is_disconnected():
            raise HTTPException(499, "Caller disconnected")
        try:
            await asyncio.wait_for(wake.wait(), min(remaining, 1))
        except TimeoutError:
            pass
    item = await Stores.get_store_by_id(target)
    # Metadata stays in headers.
    response.headers["ETag"] = f'"{item.rev}"'
    response.headers["X-Updated-At"] = item.updated_at.isoformat()
    response.headers["X-Updated-By"] = item.updated_by
    return item.data if key is None else {k: item.data[k] for k in key if k in item.data}


@router.patch("/stores/{store}", operation_id="update_store", max_body_size=(MAX_STORE_MIB + 1) * 1024 * 1024)
async def update_store(
    grant: Caller, store: StoreRef,
    data: Annotated[dict[str, Any], Body(description="Only what changes, at any depth. Null removes a key.",
                                         examples=[{"milk": {"done": True}, "bread": None}])],
    rev: Annotated[Revision | None, Query(description="Only save if the store still has this rev. Omit to save regardless.")] = None,
) -> StoreUpdate:
    """Merge changes into a store and keep the rest, without reading first. Attached screens update live.
    Arrays replace in full, so give each entry of a shared list its own key instead of using an array."""
    item = await Stores.update_store_data_by_id(find_store(grant, store, write=True).id, data, author(grant), rev)
    return StoreUpdate(ok=True, rev=item.rev)


# Administration


@admin.get("")
async def get_stores() -> list[StoreModel]:
    return list(Stores.records.values())


@admin.patch("/{id}")
async def rename_store(id: str, body: Label) -> StoreModel:
    store = await Stores.update_store_name_by_id(id, body.name)
    store_events.publish_stores()
    return store


@admin.delete("/{id}")
async def delete_store(id: str) -> Success:
    await Stores.delete_store_by_id(id)
    access.forget_store(id)
    store_events.publish_stores()
    return Success(ok=True)
