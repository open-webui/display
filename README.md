# Display

**Bring AI into the room.**

Turn any screen into a visual interface for your agents.

## Run

```sh
uvx odisplay@latest
```

Open [localhost:8000](http://localhost:8000) fullscreen, or use `http://<server-ip>:8000` on another device.

Use a trusted LAN or VPN. Anyone who can reach Display can see the live screen, data and linked media.

## Send HTML

Give agents the server URL (`DISPLAY_URL`) and the key in `display.key` (`DISPLAY_KEY`).

```sh
curl "$DISPLAY_URL/display" -H "X-API-Key: $DISPLAY_KEY" \
  --json '{"content":"<h1 style=\"font:8vw system-ui\">Hello, room.</h1>"}'
```

HTML stays live until replaced. Add `"duration":10` for ten seconds or send `{"content":null}` to clear.

Send `{"overlay":true,"content":"<mark>Meeting in 5 minutes</mark>"}` to connected viewers only. Overlays expire after 10 seconds by default and are never saved. Use `{"overlay":true,"content":null}` to dismiss.

[Admin](http://localhost:8000/admin) uses the same key. Preview or edit saved screens, then choose **Set live** to publish a version.

[API reference](http://localhost:8000/docs) · [Changelog](CHANGELOG.md)

<details>
<summary>Live data and media</summary>

- `GET /display` returns HTML, data and each viewer’s size, theme and fullscreen state.
- `POST /display/data` updates `display.data` and calls `display.ondata` without reloading the page.
- `POST /files` uploads media for your HTML.

</details>

<details>
<summary>MCP, Docker and configuration</summary>

### MCP

```sh
uvx --from 'odisplay[mcp]@latest' odisplay mcp --transport streamable-http
```

Connect to `$DISPLAY_URL/mcp` with `Authorization: Bearer $DISPLAY_KEY`. For stdio, omit `--transport streamable-http` and set `DISPLAY_URL` and `DISPLAY_KEY` in the client.

### Docker on Linux

```sh
export DISPLAY_KEY="$(openssl rand -hex 32)"
docker run -d --pull=always --network host --restart unless-stopped \
  -e DISPLAY_KEY -v display-data:/app/data ghcr.io/open-webui/display:latest
```

Use `:mcp` to include MCP.

### From source

Run `npm ci && npm run build` with Node 22.12+, then `uv run odisplay`.

### Configuration

Set your own key with `DISPLAY_KEY` or `DISPLAY_KEY_FILE`. Display restores the live screen on restart. Use `--no-persist` for an in-memory session.

If CORS blocks a public HTTPS feed, use `fetch('/proxy?url=' + encodeURIComponent(url))`. Restrict hosts with a comma-separated list or disable the proxy with `DISPLAY_PROXY_ALLOWED_HOSTS=''`. Anyone who can reach Display can read responses fetched with `DISPLAY_PROXY_HEADERS`.

```sh
DISPLAY_DATA=data/
DISPLAY_PERSIST=1
DISPLAY_HISTORY_LIMIT=50
DISPLAY_PROXY_ALLOWED_HOSTS='*'
MAX_HTML_MB=2
MAX_PROXY_MB=2
MAX_UPLOAD_MIB=500
MAX_MCP_FILE_MIB=2
ALLOWED_EXTENSIONS=mp4,png,jpg,jpeg,gif,webp
```

</details>

[AGPL-3.0-only](LICENSE) © 2026 Open WebUI, Inc.
