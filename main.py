import asyncio
import os
import re
import secrets
import shutil
import tempfile
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import filetype
import uvicorn
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request, Security
from fastapi.responses import FileResponse
from fastapi.security import APIKeyHeader
from fastapi.sse import EventSourceResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator
from starlette.datastructures import UploadFile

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

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
current = None
changed = asyncio.Event()


async def verify_api_key(api_key: str | None = Security(api_key_header)):
    if not api_key or not secrets.compare_digest(api_key.encode(), KEY):
        raise HTTPException(401, "Invalid API key", headers={"WWW-Authenticate": "APIKey"})


def is_local(request: Request):
    return (
        request.client is not None
        and request.client.host in {"127.0.0.1", "::1"}
        and request.url.hostname in {"localhost", "127.0.0.1", "::1"}
    )


async def require_local(request: Request):
    if not is_local(request):
        raise HTTPException(403, "Open the display on localhost")


@app.get("/", include_in_schema=False, dependencies=[Depends(require_local)])
async def index():
    return FileResponse(frontend / "index.html", headers={
        "Cache-Control": "no-store", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"
    })


@app.get("/events", include_in_schema=False, dependencies=[Depends(require_local)], response_class=EventSourceResponse)
async def events():
    while True:
        event = changed
        yield current
        await event.wait()


class DisplayRequest(BaseModel):
    content: str = Field(pattern=r"\S", description="HTML to display", examples=["<h1>Hello</h1>"])

    @model_validator(mode="before")
    @classmethod
    def accept_html(cls, data: object) -> object:
        if isinstance(data, bytes):
            try:
                return {"content": data.decode()}
            except UnicodeDecodeError:
                raise HTTPException(400, "Expected UTF-8 HTML")
        return data


@app.post(
    "/display",
    dependencies=[Depends(verify_api_key)],
    max_body_size=MAX_HTML_MB * 1_000_000,
    description=f"Replace the screen with JSON or raw HTML ({MAX_HTML_MB} MB maximum).",
    openapi_extra={"requestBody": {"content": {
        "text/html": {"schema": {"type": "string"}, "example": "<h1>Hello</h1>"}
    }}},
)
async def display(data: Annotated[DisplayRequest, Body()]):
    global current, changed
    current = data.content
    changed.set()
    changed = asyncio.Event()
    return {"ok": True}


@app.delete("/display", dependencies=[Depends(verify_api_key)])
async def clear_display():
    global current, changed
    current = None
    changed.set()
    changed = asyncio.Event()
    return {"ok": True}


def file_path(name: str, *, existing: bool = True) -> Path:
    path = files / name
    if not filename.fullmatch(name) or len(name.encode()) > 255 or path.is_symlink():
        raise HTTPException(400, "Invalid media filename")
    if existing and not path.is_file():
        raise HTTPException(404, "File not found")
    return path


def describe(path: Path):
    return {"name": path.name, "size": path.stat().st_size, "url": f"/files/{quote(path.name)}"}


@app.get("/files", dependencies=[Depends(verify_api_key)])
def list_files():
    return [describe(p) for p in sorted(files.iterdir())
            if filename.fullmatch(p.name) and not p.is_symlink() and p.is_file()]


@app.get("/files/{name}")
async def download_file(name: str, request: Request, api_key: str | None = Security(api_key_header)):
    if not is_local(request):
        await verify_api_key(api_key)
    return FileResponse(file_path(name), headers={"Cache-Control": "no-store"})


# Multipart parsing is deferred until after authentication, so declare the form for Swagger.
file_body = {"required": True, "content": {"multipart/form-data": {"schema": {
    "type": "object", "required": ["file"],
    "properties": {"file": {"type": "string", "format": "binary"}},
}}}}


@app.post("/files", status_code=201, dependencies=[Depends(verify_api_key)],
          openapi_extra={"requestBody": file_body})
@app.put("/files/{name}", dependencies=[Depends(verify_api_key)], openapi_extra={
    "requestBody": file_body,
    "parameters": [{"name": "name", "in": "path", "required": True, "schema": {"type": "string"}}],
})
async def upload(request: Request, content_length: Annotated[int | None, Header(include_in_schema=False)] = None):
    if content_length is None:
        raise HTTPException(411, "Content-Length required")
    if content_length > MAX_UPLOAD + 65536:  # Allow multipart framing.
        raise HTTPException(413, f"Maximum upload size is {MAX_UPLOAD_MIB} MiB")

    # Parse multipart only after API key validation.
    async with request.form(max_files=1, max_fields=0) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise HTTPException(422, "Expected a file field")
        if file.size is None or file.size > MAX_UPLOAD:
            raise HTTPException(413, f"Maximum upload size is {MAX_UPLOAD_MIB} MiB")
        replace = request.method == "PUT"
        name = request.path_params.get("name", file.filename or "")
        path = file_path(name, existing=replace)
        extension = path.suffix.lower().lstrip(".").replace("jpeg", "jpg")
        if filetype.guess_extension(await file.read(8192)) != extension:
            raise HTTPException(415, "File contents do not match the extension")

        await file.seek(0)
        with tempfile.NamedTemporaryFile(dir=files, delete=False) as output:
            temp = Path(output.name)
            try:
                await asyncio.to_thread(shutil.copyfileobj, file.file, output)
                output.flush()
                if replace:
                    temp.replace(file_path(name))
                else:
                    os.link(temp, path)
            except FileExistsError:
                raise HTTPException(409, "File exists. Use PUT to replace it")
            finally:
                temp.unlink(missing_ok=True)
        return describe(path)


@app.delete("/files/{name}", dependencies=[Depends(verify_api_key)])
def delete_file(name: str):
    file_path(name).unlink()
    return {"ok": True}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, proxy_headers=False)
