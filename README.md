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

From source, build once with `npm ci && npm run build` (Node 22.12+). The ZIP is prebuilt.

```sh
uv run main.py
```

Open [localhost:8000](http://localhost:8000) fullscreen. Use the server’s trusted LAN or VPN URL and the key in `display.key`.

### Docker on Linux

```sh
docker build -t display .
export DISPLAY_KEY="$(openssl rand -hex 32)"
docker run -d --network host --restart unless-stopped \
  -e DISPLAY_KEY -v display-data:/app/data display
```

### Defaults

```sh
DISPLAY_DATA=data/
MAX_HTML_MB=2
MAX_UPLOAD_MIB=500
ALLOWED_EXTENSIONS=mp4,png,jpg,jpeg,gif,webp
```

[AGPL-3.0-only](LICENSE) © 2026 Open WebUI, Inc.
