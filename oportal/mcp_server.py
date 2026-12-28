"""Serve Portal and MCP together, or connect a stdio client to a running Portal."""

import asyncio
import base64
import io
import os
import secrets
from typing import Annotated

from fastapi import HTTPException, UploadFile
from fastmcp import Client, FastMCP
from fastmcp.exceptions import ResourceError, ToolError
from fastmcp.resources import ResourceContent, ResourceResult
from fastmcp.tools import ToolResult
from fastmcp.server import create_proxy
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.dependencies import get_access_token
from fastmcp.server.providers.openapi import MCPType, RouteMap
from mcp_types import AudioContent, ImageContent, ResourceLink
from pydantic import Field
from starlette.applications import Starlette

from .media import MediaRequest, MediaType
from .notifications import EventPage, Timestamp
from .trusted import OriginIsolation
from .viewer import Target


def stdio(url: str, key: str) -> None:
    client = Client(f"{url}/mcp", auth=key)
    create_proxy(client, name="Portal").run(transport="stdio", show_banner=False)


def http_app() -> Starlette:
    from .access import Grant, authenticate as lookup
    from .main import (MAX_HTML_MB, MAX_UPLOAD_MIB, FileInfo, app, extensions, file_path, event_filter,
                       lifespan, capture, notifications, save_file)

    class ApiKeyVerifier(TokenVerifier):
        async def verify_token(self, token: str) -> AccessToken | None:
            grant = lookup(token)
            if not grant:
                return None
            return AccessToken(token=token, client_id=grant.id or grant.role, scopes=[grant.role])

    def caller(*, admin=False) -> Grant:
        token = get_access_token()
        grant = lookup(token.token) if token else None
        if not grant or (admin and grant.role != "admin"):
            raise ToolError("Admin API key required" if admin else "Invalid API key")
        return grant

    async def authenticate(request):
        # The shared ASGI client must use the calling MCP session's permissions.
        token = get_access_token()
        if token is None:
            raise ToolError("Missing API key")
        request.headers["X-API-Key"] = token.token

    # MCP arguments are JSON. Adapt multipart uploads and binary responses below.
    mcp = FastMCP.from_fastapi(
        app=app,
        lifespan=lifespan,
        auth=ApiKeyVerifier(),
        httpx_client_kwargs={"event_hooks": {"request": [authenticate]}},
        forward_client_headers=False,
        route_maps=[
            RouteMap(methods=["GET"], pattern=r"^/portal/events$", mcp_type=MCPType.EXCLUDE),
            RouteMap(methods=["POST"], pattern=r"^/portal/media$", mcp_type=MCPType.EXCLUDE),
            RouteMap(methods=["POST", "PUT"], pattern=r"^/files", mcp_type=MCPType.EXCLUDE),
            RouteMap(methods=["GET"], pattern=r"^/files/", mcp_type=MCPType.EXCLUDE),
        ],
    )

    @mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False})
    async def get_portal_events(
        viewer: Target | None = None, key: str | list[str] | None = None,
        start_time: Timestamp | None = None, end_time: Timestamp | None = None,
        last_event_id: str | None = None,
    ) -> EventPage:
        """Poll retained changes by viewer ID or name and one or more state keys.
        RFC 3339 start_time is inclusive, end_time exclusive. Resume with last_event_id.
        If truncated, refresh state with get_portal."""
        keys = [key] if isinstance(key, str) else key or []
        try:
            filters = event_filter(caller(), viewer, keys, start_time, end_time)
        except HTTPException as exc:
            raise ToolError(exc.detail) from None
        except ValueError as exc:
            raise ToolError(str(exc)) from None
        return notifications.read(filters, last_event_id)

    # Video has no inline MCP content type. Hold it only until the first read or expiry.
    videos: dict[str, tuple[bytes, str, Grant, str]] = {}
    video_slots = asyncio.Semaphore(4)

    def discard_video(key: str):
        video = videos.pop(key, None)
        if video:
            video_slots.release()
        return video

    @mcp.resource("portal://media/{key}")
    async def read_video(key: str) -> ResourceResult:
        """Read a captured video once within 60 seconds."""
        grant = caller()
        video = videos.get(key)
        if not video or grant != video[2] or not grant.allows(video[3]):
            raise ResourceError("Video unavailable or expired")
        discard_video(key)
        return ResourceResult([ResourceContent(video[0], mime_type=video[1])])

    @mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False})
    async def get_portal_media(
        type: MediaType, viewer: str | None = None,
        duration: Annotated[float | None, Field(gt=0, le=30)] = None, audio: bool = False,
    ) -> ToolResult:
        """Capture image, audio or video from enabled viewer inputs. Specify viewer if ambiguous.
        Recordings default to 5s (max 30). Use audio=true for sound on video. Read video once within 60s."""
        data = MediaRequest(type=type, viewer=viewer, duration=duration, audio=audio)
        if type == "video":
            if video_slots.locked():
                raise ToolError("Read outstanding video resources before requesting more")
            await video_slots.acquire()
        try:
            grant = caller()
            body, mime = await capture(grant, data)
        except BaseException as exc:
            if type == "video":
                video_slots.release()
            if isinstance(exc, HTTPException):
                raise ToolError(exc.detail) from None
            raise
        if type == "video":
            key = secrets.token_urlsafe(24)
            videos[key] = (body, mime, grant, data.viewer)
            asyncio.get_running_loop().call_later(60, discard_video, key)
            link = ResourceLink(uri=f"portal://media/{key}", name="video." + mime.split("/")[1],
                                mimeType=mime, size=len(body))
            return ToolResult(content=[link])
        block = ImageContent if type == "image" else AudioContent
        return ToolResult(content=[block(data=base64.b64encode(body).decode(), mimeType=mime)])

    limit_mib = min(int(os.getenv("MAX_MCP_FILE_MIB", "2")), MAX_UPLOAD_MIB)
    if limit_mib < 1:
        raise RuntimeError("MAX_MCP_FILE_MIB must be a positive integer")
    limit = limit_mib * 1024 * 1024
    encoded_limit = 4 * ((limit + 2) // 3)
    too_large = f"Maximum MCP transfer is {limit_mib} MiB. Use the /files HTTP API for larger files."
    Filename = Annotated[str, Field(description=f"Media filename. Extensions: {extensions}.")]
    Media = Annotated[str, Field(max_length=encoded_limit, description=f"Base64 data, up to {limit_mib} MiB decoded.")]

    def upload(name: str, data_base64: str, *, replace: bool) -> FileInfo:
        caller(admin=True)
        data = base64.b64decode(data_base64, validate=True)
        if len(data) > limit:
            raise ValueError(too_large)
        file = UploadFile(io.BytesIO(data), filename=name)
        return save_file(file, name, replace=replace)

    @mcp.tool
    def create_file(name: Filename, data_base64: Media) -> FileInfo:
        """Store new media without changing the screen. Use the returned URL in HTML."""
        return upload(name, data_base64, replace=False)

    @mcp.tool
    def replace_file(name: Filename, data_base64: Media) -> FileInfo:
        """Replace existing media at the same URL without changing the screen."""
        token = get_access_token()
        if not token or "admin" not in token.scopes:
            raise ToolError("Admin API key required")
        return upload(name, data_base64, replace=True)

    @mcp.tool
    def download_file(name: Filename) -> str:
        """Read a small media file as base64. Use HTTP for large files."""
        caller(admin=True)
        with file_path(name).open("rb") as file:
            data = file.read(limit + 1)
        if len(data) > limit:
            raise ValueError(too_large)
        return base64.b64encode(data).decode()

    http = mcp.http_app(
        path="/mcp", stateless_http=True,
        max_request_body_size=max(encoded_limit, MAX_HTML_MB * 1_000_000) + 65536,
    )
    http.add_middleware(OriginIsolation)
    http.mount("/", app)
    return http
