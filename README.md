# Display

**Bring AI into the room.**

Turn any screen into a visual interface for your agents.

## Send to the screen

Give the agent the server URL and API key.

```sh
curl "$DISPLAY_URL/display" -H "X-API-Key: $DISPLAY_KEY" \
  --json '{"content":"<h1 style=\"font:8vw system-ui\">Hello, room.</h1>"}'
```

Each `POST /display` replaces the screen and cancels pending items. Send raw HTML or JSON.

| Action | JSON |
| --- | --- |
| Show until replaced | `{"content":"Hello"}` |
| Show for 10 seconds | `{"content":"Ready","duration":10}` |
| Play in order | `{"content":[{"content":"First","duration":5},{"content":"Second","duration":3}]}` |
| Clear | `{"content":null}` |

Durations are in seconds. Sequences play once, then clear. Add `"loop":true` alongside `content` to repeat until replaced or cleared. `GET /display` returns `{"content":"…"}` with the current HTML or `{"content":null}` when idle.

Upload assets to `/files` and reference them by URL. [API docs](http://localhost:8000/docs)

## Run

```sh
uvx odisplay@latest
```

Open [localhost:8000](http://localhost:8000) or `http://<server-ip>:8000/` fullscreen on any device.

To keep the screen awake, use localhost or HTTPS and keep the tab visible. On Ubuntu, you can also disable **Screen Blank** and **Automatic Suspend** in **Settings → Power**.

Anyone who can reach the server can see the live screen and its linked media. Use a trusted LAN or VPN. Give agents the server URL and the key in `display.key`.

```sh
uvx odisplay@latest run --host 0.0.0.0 --port 8000 --api-key "$DISPLAY_KEY"
```

Set a key with `--api-key`, `DISPLAY_KEY` or `DISPLAY_KEY_FILE`. An empty `--api-key ""` uses the TOML key or `display.key`, creating one if needed.

Both `run` and `mcp` accept `--cwd` and `--config`. TOML supports `host`, `port` and `api_key`.

From source, run `npm ci && npm run build` once (Node 22.12+), then `uv run odisplay`.

### MCP

Serve the viewer, REST API and MCP together.

```sh
uvx --from 'odisplay[mcp]@latest' odisplay mcp --transport streamable-http
```

Connect to `$DISPLAY_URL/mcp` with `Authorization: Bearer $DISPLAY_KEY`. For stdio, set `DISPLAY_URL` and `DISPLAY_KEY` in the client and run `uvx --from 'odisplay[mcp]@latest' odisplay mcp`.

MCP transfers media as base64 up to 2 MiB by default. Use `/files` for larger uploads.

### Docker on Linux

Run the Alpine image for AMD64 or ARM64.

```sh
export DISPLAY_KEY="$(openssl rand -hex 32)"
docker run -d --pull=always --network host --restart unless-stopped \
  -e DISPLAY_KEY -v display-data:/app/data ghcr.io/open-webui/display:latest
```

For MCP, replace `:latest` with `:mcp`. It also serves the viewer and REST API.

### Defaults

```sh
DISPLAY_DATA=data/
MAX_HTML_MB=2
MAX_UPLOAD_MIB=500
MAX_MCP_FILE_MIB=2
ALLOWED_EXTENSIONS=mp4,png,jpg,jpeg,gif,webp
```

[AGPL-3.0-only](LICENSE) © 2026 Open WebUI, Inc.
