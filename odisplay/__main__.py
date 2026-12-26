import argparse
import os
import secrets
from pathlib import Path

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(prog="odisplay", description="Run Open WebUI Display.")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", default=8000, type=int)
    mcp = parser.add_subparsers(dest="command").add_parser("mcp", help="Connect over stdio or serve Display with MCP.")
    mcp.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    mcp.add_argument("--host", default=argparse.SUPPRESS)
    mcp.add_argument("--port", default=argparse.SUPPRESS, type=int)
    args = parser.parse_args()

    if args.command == "mcp":
        try:
            from . import mcp_server
        except ModuleNotFoundError as exc:
            if exc.name != "fastmcp":
                raise
            parser.error("Install odisplay[mcp] or run uvx --from 'odisplay[mcp]' odisplay mcp")

    key_file = Path("display.key")
    if args.command == "mcp" and args.transport == "stdio":
        url = os.getenv("DISPLAY_URL", "http://127.0.0.1:8000").rstrip("/")
        key = os.getenv("DISPLAY_KEY")
        if not key and not os.getenv("DISPLAY_URL") and key_file.is_file():
            key = key_file.read_text().strip()
        if not key:
            parser.error("Set DISPLAY_KEY to connect to Display")
        mcp_server.stdio(url, key)
        return

    if not os.getenv("DISPLAY_KEY"):
        if not key_file.exists():
            key_file.touch(mode=0o600, exist_ok=False)
            key_file.write_text(secrets.token_hex(32) + "\n")
        os.environ["DISPLAY_KEY"] = key_file.read_text().strip()
        print(f"API key stored in {key_file.resolve()}")

    from .main import app

    server = mcp_server.http_app() if args.command == "mcp" else app
    uvicorn.run(server, host=args.host, port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
