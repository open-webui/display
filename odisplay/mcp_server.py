"""Serve Display and MCP together, or connect a stdio client to a running Display."""

import base64
import io
import os
import secrets
from typing import Annotated

from fastapi import UploadFile
from fastmcp import Client, FastMCP
from fastmcp.server import create_proxy
from fastmcp.server.auth import AccessToken, TokenVerifier
from fastmcp.server.providers.openapi import MCPType, RouteMap
from pydantic import Field
from starlette.applications import Starlette


def stdio(url: str, key: str) -> None:
    client = Client(f"{url}/mcp", auth=key)
    create_proxy(client, name="Display").run(transport="stdio", show_banner=False)


def http_app() -> Starlette:
    from .main import KEY, MAX_HTML_MB, MAX_UPLOAD_MIB, FileInfo, app, extensions, file_path, lifespan, save_file

    class ApiKeyVerifier(TokenVerifier):
        async def verify_token(self, token: str) -> AccessToken | None:
            if not secrets.compare_digest(token.encode(), KEY):
                return None
            return AccessToken(token=token, client_id="display", scopes=[])

    # MCP arguments are JSON. Adapt multipart uploads and binary responses below.
    mcp = FastMCP.from_fastapi(
        app=app,
        lifespan=lifespan,
        auth=ApiKeyVerifier(),
        httpx_client_kwargs={"headers": {"X-API-Key": KEY.decode()}},
        forward_client_headers=False,
        route_maps=[
            RouteMap(methods=["POST", "PUT"], pattern=r"^/files", mcp_type=MCPType.EXCLUDE),
            RouteMap(methods=["GET"], pattern=r"^/files/", mcp_type=MCPType.EXCLUDE),
        ],
    )

    limit_mib = min(int(os.getenv("MAX_MCP_FILE_MIB", "2")), MAX_UPLOAD_MIB)
    if limit_mib < 1:
        raise RuntimeError("MAX_MCP_FILE_MIB must be a positive integer")
    limit = limit_mib * 1024 * 1024
    encoded_limit = 4 * ((limit + 2) // 3)
    too_large = f"Maximum MCP transfer is {limit_mib} MiB. Use the /files HTTP API for larger files."
    Filename = Annotated[str, Field(description=f"Media filename. Extensions: {extensions}.")]
    Media = Annotated[str, Field(max_length=encoded_limit, description=f"Base64 data, up to {limit_mib} MiB decoded.")]

    def upload(name: str, data_base64: str, *, replace: bool) -> FileInfo:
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
        return upload(name, data_base64, replace=True)

    @mcp.tool
    def download_file(name: Filename) -> str:
        """Read a small media file as base64. Use HTTP for large files."""
        with file_path(name).open("rb") as file:
            data = file.read(limit + 1)
        if len(data) > limit:
            raise ValueError(too_large)
        return base64.b64encode(data).decode()

    http = mcp.http_app(
        path="/mcp", stateless_http=True,
        max_request_body_size=max(encoded_limit, MAX_HTML_MB * 1_000_000) + 65536,
    )
    http.mount("/", app)
    return http
