# Portal

**Bring AI into the room.**

Open WebUI Portal turns any screen into a visual interface for your agents.

## Run

```sh
uvx oportal@latest
```

Open [localhost:8000](http://localhost:8000) fullscreen, or use `http://<server-ip>:8000` on another device.

Use a trusted LAN or VPN. Anyone who can reach Portal can see the live screen, data and linked media.

<details>
<summary>Upgrading from Display</summary>

The `odisplay` command now runs `oportal`. Both commands use Portal's configuration and API.

- Before starting Portal, rename `display.key` to `portal.key` to keep your key. Rename `DISPLAY_*` variables to `PORTAL_*` and move `config.toml` from the `odisplay` directory to `oportal` under `/etc` or `~/.config`.
- Keep the same data directory. With Docker, mount your existing volume (for example, `-v display-data:/app/data`) when switching to `ghcr.io/open-webui/portal`.
- Replace `/display` with `/portal` in requests and `display` with `portal` in MCP tool names, including `get_portal`, `set_portal` and `set_portal_data`.
- Update saved HTML that uses `display.data` or `display.ondata` to use `portal.data` or `portal.ondata`. Portal leaves stored HTML unchanged.

</details>

## Send HTML

Give agents the server URL (`PORTAL_URL`) and the key in `portal.key` (`PORTAL_KEY`).

```sh
curl "$PORTAL_URL/portal" -H "X-API-Key: $PORTAL_KEY" \
  --json '{"content":"<h1 style=\"font:8vw system-ui\">Hello, room.</h1>"}'
```

HTML stays live until replaced. Add `"duration":10` for ten seconds or send `{"content":null}` to clear.

Send `{"overlay":true,"content":"<mark>Meeting in 5 minutes</mark>"}` to connected viewers only. Overlays expire after 10 seconds by default and are never saved. Use `{"overlay":true,"content":null}` to dismiss.

[Admin](http://localhost:8000/admin) uses the same key. Preview or edit saved screens, then choose **Set live** to publish a version.

[API reference](http://localhost:8000/docs) · [Changelog](CHANGELOG.md)

## Request an image or recording

Open the viewer on **HTTPS or localhost**. Choose **Viewer settings** (the gear), name the viewer and turn on the camera or microphone you want to share. Both switches default to off. Turning a device off preserves your selection. Enabling a device or changing it while enabled briefly opens it for a permission check. **Save** allows anyone with the API key to use the selected devices while the viewer tab is visible. These choices stay in this browser.

Use `GET /portal` or `get_portal` to see each viewer's name, connection ID and enabled inputs. Use the ID to distinguish viewers with the same name. IDs change on reconnect. You can omit `viewer` when exactly one connected viewer has the required inputs.

```sh
curl --fail-with-body "$PORTAL_URL/portal/media" -H "X-API-Key: $PORTAL_KEY" \
  --json '{"viewer":"Kitchen","type":"image"}' -o kitchen.jpg
```

Send the same JSON to `POST /portal/media` or MCP `get_portal_media`.

| Request | Inputs |
| --- | --- |
| `{"type":"image"}` | Camera |
| `{"type":"audio","duration":5}` | Microphone |
| `{"type":"video","duration":10}` | Camera |
| `{"type":"video","duration":10,"audio":true}` | Camera and microphone |

Recordings default to 5 seconds and can run for up to 30 seconds. Video is silent by default. An indicator shows which inputs are in use. Recordings send automatically after the requested duration. Hiding the tab stops capture.

HTTP returns the media bytes. Check `Content-Type` for the format (JPEG, WebM, MP4 or Ogg). MCP returns native image and audio content. Read a video link with `resources/read` once within 60 seconds. Captures stay in memory and never enter saved screens or `/files`.

Requests require an API key. A disabled input or cancelled capture returns `403`, an unavailable viewer or device returns `404`, and a busy or ambiguous viewer returns `409`. The size limit is 16 MiB per capture (`413`). Invalid options return `422` and timeouts return `504`.

<details>
<summary>Live data and media</summary>

- `GET /portal` returns HTML, data and each viewer’s size, theme and fullscreen state.
- `POST /portal/data` updates `portal.data` and calls `portal.ondata` without reloading the page.
- `POST /files` uploads media for your HTML.

</details>

<details>
<summary>MCP, Docker and configuration</summary>

### MCP

```sh
uvx --from 'oportal[mcp]@latest' oportal mcp --transport streamable-http
```

Connect to `$PORTAL_URL/mcp` with `Authorization: Bearer $PORTAL_KEY`. For stdio, omit `--transport streamable-http` and set `PORTAL_URL` and `PORTAL_KEY` in the client.

### Docker on Linux

```sh
export PORTAL_KEY="$(openssl rand -hex 32)"
docker run -d --pull=always --network host --restart unless-stopped \
  -e PORTAL_KEY -v portal-data:/app/data ghcr.io/open-webui/portal:latest
```

Use `:mcp` to include MCP.

### From source

Run `npm ci && npm run build` with Node 22.12+, then `uv run oportal`.

### Configuration

Set your own key with `PORTAL_KEY` or `PORTAL_KEY_FILE`. Portal restores the live screen on restart. Use `--no-persist` for an in-memory session.

If CORS blocks a public HTTPS feed, use `fetch('/proxy?url=' + encodeURIComponent(url))`. Restrict hosts with a comma-separated list or disable the proxy with `PORTAL_PROXY_ALLOWED_HOSTS=''`. Anyone who can reach Portal can read responses fetched with `PORTAL_PROXY_HEADERS`.

```sh
PORTAL_DATA=data/
PORTAL_PERSIST=1
PORTAL_HISTORY_LIMIT=50
PORTAL_PROXY_ALLOWED_HOSTS='*'
MAX_HTML_MB=2
MAX_PROXY_MB=2
MAX_UPLOAD_MIB=500
MAX_MCP_FILE_MIB=2
ALLOWED_EXTENSIONS=mp4,png,jpg,jpeg,gif,webp
```

</details>

[AGPL-3.0-only](LICENSE) © 2026 Open WebUI, Inc.
