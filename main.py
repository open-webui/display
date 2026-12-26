import asyncio
import os
import re
import secrets
import shutil
import tempfile
from collections.abc import AsyncIterator
from itertools import cycle
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import filetype
import uvicorn
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request, Response, Security, UploadFile
from fastapi import Path as PathParam
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from fastapi.sse import EventSourceResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ValidationError, model_validator

app = FastAPI(title="Display", redoc_url=None)
frontend = Path(__file__).with_name("build")
app.mount("/_app", StaticFiles(directory=frontend / "_app", check_dir=False))
files = Path(os.getenv("DISPLAY_DATA", Path(__file__).with_name("data")))
files.mkdir(exist_ok=True, parents=True)
MAX_HTML_MB = int(os.getenv("MAX_HTML_MB", "2"))
MAX_UPLOAD_MIB = int(os.getenv("MAX_UPLOAD_MIB", "500"))
MAX_UPLOAD = MAX_UPLOAD_MIB * 1024 * 1024
if MAX_HTML_MB < 1 or MAX_UPLOAD_MIB < 1:
    raise RuntimeError("MAX_HTML_MB and MAX_UPLOAD_MIB must be positive integers")

extensions = os.getenv("ALLOWED_EXTENSIONS", "mp4,png,jpg,jpeg,gif,webp")
allowed = {ext.strip().lower().lstrip(".") for ext in extensions.split(",")}
if not all(re.fullmatch(r"[a-z0-9]+", ext) for ext in allowed):
    raise RuntimeError("ALLOWED_EXTENSIONS must be a comma-separated list of file extensions")
filename = re.compile(r"[\w-][\w .-]{0,119}\.(?:" + "|".join(allowed) + ")", re.I)

KEY = os.environ.get("DISPLAY_KEY", "").encode()
if not KEY and __name__ == "__main__":
    key_file = Path(__file__).with_name("display.key")
    if not key_file.exists():
        key_file.touch(mode=0o600, exist_ok=False)
        key_file.write_text(secrets.token_hex(32) + "\n")
    KEY = key_file.read_bytes().strip()
    print(f"API key stored in {key_file}")
if not KEY:
    raise RuntimeError("Set DISPLAY_KEY before starting Display")

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False, description="Server DISPLAY_KEY")
timer: asyncio.TimerHandle | None = None
current = None
changed = asyncio.Event()


async def verify_api_key(api_key: str | None = Security(api_key_header)) -> None:
    if not api_key or not secrets.compare_digest(api_key.encode(), KEY):
        raise HTTPException(401, "Invalid API key", headers={"WWW-Authenticate": "APIKey"})


def is_local(request: Request) -> bool:
    return (
        request.client is not None
        and request.client.host in {"127.0.0.1", "::1"}
        and request.url.hostname in {"localhost", "127.0.0.1", "::1"}
    )


async def require_local(request: Request) -> None:
    if not is_local(request):
        raise HTTPException(403, "Open the display on localhost")


@app.get("/", include_in_schema=False, dependencies=[Depends(require_local)])
async def index() -> FileResponse:
    return FileResponse(frontend / "index.html", headers={
        "Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"
    })


@app.get("/events", include_in_schema=False, dependencies=[Depends(require_local)], response_class=EventSourceResponse)
async def events() -> AsyncIterator[str | None]:
    while True:
        event = changed
        yield current
        await event.wait()


HTML = Annotated[str, Field(pattern=r"\S", description="Non-blank HTML rendered in a sandbox.")]
Duration = Annotated[float, Field(gt=0, strict=True, allow_inf_nan=False, description="Seconds to show this item.")]


class DisplayItem(BaseModel, extra="forbid"):
    """One timed step in a sequence."""

    content: HTML
    duration: Duration


class DisplayRequest(BaseModel, extra="forbid"):
    """Replace the display with HTML, a sequence of timed items, or null to clear."""

    content: HTML | Annotated[list[DisplayItem], Field(min_length=1)] | None = Field(
        description="HTML, a nonempty sequence played in order, or null to clear."
    )
    duration: Duration | None = Field(
        default=None, description="Seconds before clearing a single HTML item. Omit to keep it on screen."
    )
    loop: bool = Field(
        default=False, strict=True, description="Repeat a sequence until replaced or cleared."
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
    def validate_playback(self) -> "DisplayRequest":
        if self.duration is not None and not isinstance(self.content, str):
            raise ValueError("Only single HTML posts accept a top-level duration")
        if self.loop and not isinstance(self.content, list):
            raise ValueError("Only sequences can loop")
        return self


class DisplayState(BaseModel):
    content: str | None = Field(description="HTML currently on screen, or null when idle.")


class Success(BaseModel):
    ok: bool = Field(description="True when the server accepted the request.")


@app.get("/display", dependencies=[Depends(verify_api_key)], operation_id="get_display")
async def get_display(response: Response) -> DisplayState:
    """Read the current HTML without interrupting playback."""
    response.headers["Cache-Control"] = "no-store"
    return DisplayState(content=current)


@app.post(
    "/display",
    operation_id="set_display",
    dependencies=[Depends(verify_api_key)],
    max_body_size=MAX_HTML_MB * 1_000_000,
    description=(
        "Replace the screen and cancel any pending items. Send HTML, a timed sequence, or null to clear. "
        "Durations are in seconds. Sequences play once and clear unless loop is true. "
        f"Raw text/html stays on screen until replaced. Maximum request size: {MAX_HTML_MB} MB."
    ),
    openapi_extra={"requestBody": {"content": {
        "text/html": {"schema": {"type": "string"}, "example": "<h1>Hello</h1>"}
    }}},
)
async def set_display(data: Annotated[DisplayRequest, Body(openapi_examples={
    "single": {"summary": "Show HTML", "value": {"content": "<h1>Hello</h1>"}},
    "timed": {"summary": "Show for 10 seconds", "value": {"content": "<h1>Ready</h1>", "duration": 10}},
    "sequence": {"summary": "Play a sequence", "value": {"content": [
        {"content": "<h1>First</h1>", "duration": 5},
        {"content": "<h1>Second</h1>", "duration": 5},
    ]}},
    "loop": {"summary": "Loop until replaced", "value": {"loop": True, "content": [
        {"content": "<h1>First</h1>", "duration": 5},
        {"content": "<h1>Second</h1>", "duration": 5},
    ]}},
})]) -> Success:
    sequence = data.content if isinstance(data.content, list) else [data]
    items = cycle(sequence) if data.loop else iter(sequence)
    loop = asyncio.get_running_loop()

    def advance() -> None:
        global current, changed, timer
        item = next(items, None)
        current = item.content if item else None
        changed.set()
        changed = asyncio.Event()
        timer = loop.call_later(item.duration, advance) if item and item.duration else None

    if timer:
        timer.cancel()
    advance()
    return Success(ok=True)


class FileInfo(BaseModel):
    name: str = Field(description="Stored filename, including extension.")
    size: int = Field(ge=0, description="File size in bytes.")
    url: str = Field(description="Relative URL to use in displayed HTML.", examples=["/files/clip.mp4"])


def file_path(name: str, *, existing: bool = True) -> Path:
    path = files / name
    if not filename.fullmatch(name) or len(name.encode()) > 255 or path.is_symlink():
        raise HTTPException(400, "Invalid media filename")
    if existing and not path.is_file():
        raise HTTPException(404, "File not found")
    return path


def describe(path: Path) -> FileInfo:
    return FileInfo(name=path.name, size=path.stat().st_size, url=f"/files/{quote(path.name)}")


@app.get("/files", dependencies=[Depends(verify_api_key)], operation_id="list_files")
def list_files() -> list[FileInfo]:
    """List stored media and the URLs available to the display."""
    return [describe(p) for p in sorted(files.iterdir())
            if filename.fullmatch(p.name) and not p.is_symlink() and p.is_file()]


Filename = Annotated[str, PathParam(description="Stored filename returned by POST /files.", examples=["clip.mp4"])]


@app.get(
    "/files/{name}", operation_id="download_file", response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}},
)
async def download_file(name: Filename, request: Request, api_key: str | None = Security(api_key_header)) -> FileResponse:
    """Download media bytes. Only the local viewer can omit the API key."""
    if not is_local(request):
        await verify_api_key(api_key)
    return FileResponse(file_path(name), headers={"Cache-Control": "no-store"})


class FileUpload(BaseModel):
    file: UploadFile = Field(description=f"Media file up to {MAX_UPLOAD_MIB} MiB. Extensions: {extensions}.")


# Keep multipart parsing after API key validation.
upload_schema = {"requestBody": {"required": True, "content": {
    "multipart/form-data": {"schema": FileUpload.model_json_schema()}
}}}


async def uploaded_file(
    request: Request, content_length: Annotated[int | None, Header(include_in_schema=False)] = None
) -> AsyncIterator[UploadFile]:
    if content_length is None:
        raise HTTPException(411, "Content-Length required")
    if content_length > MAX_UPLOAD + 65536:
        raise HTTPException(413, f"Maximum upload size is {MAX_UPLOAD_MIB} MiB")
    async with request.form(max_files=1, max_fields=0) as form:
        try:
            file = FileUpload.model_validate(form).file
        except ValidationError:
            raise HTTPException(422, "Expected a file field")
        if file.size is None or file.size > MAX_UPLOAD:
            raise HTTPException(413, f"Maximum upload size is {MAX_UPLOAD_MIB} MiB")
        yield file


def save_file(file: UploadFile, name: str, *, replace: bool) -> FileInfo:
    path = file_path(name, existing=replace)
    extension = path.suffix.lower().lstrip(".").replace("jpeg", "jpg")
    if filetype.guess_extension(file.file.read(8192)) != extension:
        raise HTTPException(415, "File contents do not match the extension")

    file.file.seek(0)
    with tempfile.TemporaryDirectory(dir=files) as folder:
        temp = Path(folder) / name
        with temp.open("wb") as output:
            shutil.copyfileobj(file.file, output)
        if replace:
            temp.replace(file_path(name))
        else:
            try:
                os.link(temp, path)
            except FileExistsError:
                raise HTTPException(409, "File exists. Use PUT to replace it")
    return describe(path)


@app.post("/files", status_code=201, operation_id="create_file",
          dependencies=[Depends(verify_api_key)], openapi_extra=upload_schema)
def create_file(file: Annotated[UploadFile, Depends(uploaded_file)]) -> FileInfo:
    """Store a file without changing the screen. Duplicate names return 409."""
    return save_file(file, file.filename or "", replace=False)


@app.put("/files/{name}", operation_id="replace_file",
         dependencies=[Depends(verify_api_key)], openapi_extra=upload_schema)
def replace_file(name: Filename, file: Annotated[UploadFile, Depends(uploaded_file)]) -> FileInfo:
    """Replace an existing file at the same URL without changing the screen."""
    return save_file(file, name, replace=True)


@app.delete("/files/{name}", dependencies=[Depends(verify_api_key)], operation_id="delete_file")
def delete_file(name: Filename) -> Success:
    """Delete a stored file. This does not clear the display."""
    file_path(name).unlink()
    return Success(ok=True)


# FastAPI strips null values from OpenAPI examples during schema generation.
examples = app.openapi()["paths"]["/display"]["post"]["requestBody"]["content"]["application/json"]["examples"]
examples["clear"] = {"summary": "Clear the screen", "value": {"content": None}}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, proxy_headers=False)
