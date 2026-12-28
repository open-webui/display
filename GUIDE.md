# Portal guide

[Quickstart](README.md) · [API reference](http://localhost:8000/docs) · [Changelog](CHANGELOG.md)

The examples assume `PORTAL_URL` is the server URL and `PORTAL_API_KEY` is its API key. Keep the server on a trusted LAN or VPN. Anyone who can reach it can see broadcasts and media linked from live screens. Viewer names are self-reported. Use a known viewer ID for targeted content.

## Screens and overlays

Opening Portal makes the browser ready to display screens and overlays, even if an older version saved `screen: false`. Send `{"content":"<h1>Hello, room.</h1>"}` to `POST /portal` or MCP `set_portal`. Add `"duration":10` to clear after ten seconds, or send `{"content":null}` to clear immediately. Manage saved screens in [Admin](http://localhost:8000/admin) with your [API key](#api-keys).

- `GET /portal` or `get_portal` lists connected viewers, capabilities, active overlay IDs and state. Use `viewer` to inspect one viewer's screen and data.
- Add `"viewer":"Kitchen"` to target a unique name or use its public ID. Portal remembers each browser by ID, even after a rename. Clearing browser storage gives it a new identity. Duplicate tabs get temporary IDs.
- Omit `viewer` to replace or clear **all screens**, including saved offline screens. The broadcast becomes the default for new connections. A targeted clear or expiry leaves just that viewer blank until its next screen or broadcast.
- Overlays appear above the screen, accept no clicks and leave the underlying page running. They only go to connected viewers. The default lifetime is 10 seconds. Set `duration` to zero to keep one until stopped, replaced or disconnected.

### Saved screens

Portal restores each viewer’s screen and latest `portal.data` after a reload or restart. Timers keep their original deadlines. You can update a saved viewer while it is offline. Its `get_portal` response has an empty `viewers` list until it reconnects. An unknown viewer returns `404` and an ambiguous name returns `409`.

In [Admin](http://localhost:8000/admin), choose **All screens** for the broadcast library or select a viewer for its own history. A viewer following the broadcast shows that screen as a read-only preview. Publishing a broadcast replaces individual screens and resets data while keeping their histories.

Every history operation accepts the same optional `viewer` query parameter or MCP argument. Use the same viewer when listing, saving, reading, renaming, showing or deleting revisions. Omitting it selects only the broadcast library, including when clearing history. Showing a revision restarts its duration with fresh data.

```sh
curl "$PORTAL_URL/portal/history?viewer=Kitchen" -H "X-API-Key: $PORTAL_API_KEY"
curl -X POST "$PORTAL_URL/portal/history/$REVISION_ID?viewer=Kitchen" -H "X-API-Key: $PORTAL_API_KEY"
```

### Overlays

Send a named overlay to one viewer.

```json
{
  "viewer": "Kitchen",
  "overlay": true,
  "overlay_id": "timer",
  "duration": 0,
  "content": "<output id='time'></output><script>portal.ondata = d => document.querySelector('#time').textContent = d.remaining</script>"
}
```

Update it without reloading. HTTP routing goes in the query string so arbitrary data keys are preserved.

```sh
curl "$PORTAL_URL/portal/data?viewer=Kitchen&overlay_id=timer" \
  -H "X-API-Key: $PORTAL_API_KEY" --json '{"remaining":"4:32"}'
```

The equivalent MCP arguments for `set_portal_data` are `{"viewer":"Kitchen","overlay_id":"timer","data":{"remaining":"4:32"}}`. Each update replaces `portal.data` and runs `portal.ondata`. Omit `overlay_id` to update the screen, or use an empty string for the unnamed overlay. Without a viewer, a data update reaches all matching layers and keeps their HTML. A targeted screen update can supply different data to one viewer even when it displays broadcast HTML. Overlays, trusted applications, pending results and `portal.state` stay in memory only.

Reuse an overlay ID to replace it. Send `{"viewer":"Kitchen","overlay":true,"overlay_id":"timer","content":null}` to remove it. Omitting `overlay_id` addresses the unnamed overlay. Older callers of `set_portal` may use `id` as an alias. Each viewer supports 16 overlays. You can also stop them in **Viewer settings → Advanced → Active overlays**.

## Results and observations

Use `wait` on a single viewer to get one JSON result from a screen or overlay through the original `set_portal` call.

```json
{
  "viewer": "Kitchen",
  "overlay": true,
  "overlay_id": "check",
  "wait": true,
  "timeout": 5,
  "content": "<script>portal.resolve({language: navigator.language})</script>"
}
```

This returns a response such as `{"result":{"language":"en-US"}}`. Use `portal.reject(message)` for errors. The first result wins. A waiting overlay closes on completion, rejection, timeout or caller disconnect. A primary screen remains displayed. The timeout defaults to 30 seconds, up to 120. Explicit duration still applies. With `wait` omitted, the response stays `{"ok":true}`.

For ongoing observations use `portal.updateState()` in an application.

```js
await portal.updateState({ occupancy: 2, temperature: 24 })
await portal.updateState({ temperature: null })
```

The agent reads `viewers[0].state` from `get_portal({viewer:"Kitchen"})`. To wait for a change, pass the previous response's `revision` as `since` with the same viewer selection. The server returns the latest snapshot on change or timeout (default 30 seconds, maximum 60). Check `updated_at` for the last state change. Intermediate values can be overwritten.

- `portal.viewer` exposes the viewer's public ID, name, viewport and enabled capabilities.
- `portal.state` is the current shared state. Sandboxed applications cannot read state published by trusted applications. Agent requests can read both.
- Updates follow [JSON Merge Patch](https://www.rfc-editor.org/rfc/rfc7396). Objects merge, arrays replace, and null removes a key. Applications own their top-level keys until deletion or removal. Conflicts return `409`.
- State is ephemeral. Limit updates to 10 per second per viewer, with bursts of 20. Total state is limited to 64 KiB. Individual viewer messages, including results, are limited to 128 KiB.

## Wake an agent on state changes

An application can call `portal.updateState({speaking:true})` when speech starts and `portal.updateState({speaking:false, transcript:"Turn on the light"})` when the transcript is ready. An agent runtime can poll, stream or receive a signed webhook. All three deliver the same event format.

```json
{
  "type": "statechange",
  "id": "88260cb4f3094c84a105d6fbacd59928",
  "revision": 1798416000000031,
  "timestamp": "2026-12-28T00:00:00.000031+00:00",
  "viewer": {"id": "acdf37964fe04fcbb3d5023b", "name": "Kitchen"},
  "changes": {"speaking": false, "transcript": "Turn on the light"}
}
```

Each changed top-level key carries its complete new value. A null value removes the key, including when the application stops or the viewer disconnects. Unchanged values produce no event. Clear a consumed transcript with `portal.updateState({transcript:null})` if the next utterance might be identical.

### Poll events over HTTP or MCP

`GET /portal/events` requires `X-API-Key` and returns JSON immediately. The read-only MCP tool `get_portal_events` returns the same page. Reading events leaves the buffer and viewer state unchanged.

```sh
curl --fail -G "$PORTAL_URL/portal/events" -H "X-API-Key: $PORTAL_API_KEY" \
  --data-urlencode viewer=Kitchen --data-urlencode key=transcript \
  --data-urlencode start_time=2026-12-28T00:00:00Z \
  --data-urlencode end_time=2026-12-28T00:05:00Z
```

Equivalent MCP arguments for `get_portal_events` are shown below.

```json
{
  "viewer": "Kitchen",
  "key": "transcript",
  "start_time": "2026-12-28T00:00:00Z",
  "end_time": "2026-12-28T00:05:00Z"
}
```

All filters are optional.

- `viewer` selects a public ID or name. A name can match multiple viewers. HTTP also accepts `target` as an alias.
- `key` selects top-level state keys. Repeat it in the URL or pass an array to MCP. Only matching keys appear in `changes`.
- `start_time` is inclusive and `end_time` is exclusive. Use RFC 3339 timestamps with a timezone. Encode a positive offset's `+` as `%2B`. When both are supplied, the end must be later than the start.
- `last_event_id` resumes after a previous page. Pass it with the same filters.

Each page contains `events` in publication order, `last_event_id` and `truncated`. Save the returned cursor even for empty pages. It advances past unrelated events and is null before any history exists. The cursor differs from the snapshot `revision` used by `get_portal`.

Portal keeps the latest 128 changes across all viewers in memory. A restart clears them. If the cursor is missing from the buffer or the requested window overlaps evicted history, `truncated` is true. Retained matches are still returned. Refresh the current state with `get_portal` and deduplicate by event ID.

### Stream events over HTTP

```sh
curl -N --fail -H "X-API-Key: $PORTAL_API_KEY" -H "Accept: text/event-stream" \
  "$PORTAL_URL/portal/events?viewer=Kitchen&key=speaking&key=transcript"
```

SSE starts live by default. Supplying either time bound replays the retained portion of that window. The stream continues until `end_time` or disconnect. Resume with the last processed SSE `id` in the [Last-Event-ID header](https://html.spec.whatwg.org/multipage/server-sent-events.html#last-event-id). The same viewer, key and time filters apply. A `reset` event signals a gap before retained matches are replayed.

Existing clients can continue using `/events?agent=true&target=Kitchen` with the API key. Public `/events` and `/events?viewer=true` streams remain separate from agent events. Keep the API key out of browser applications and URLs.

### Outgoing webhooks

Add one entry per destination to `~/.config/oportal/config.toml` or a file passed with `--config`. Generate a separate signing secret for each destination with `printf 'whsec_' && openssl rand -base64 32`. Protect this file and give each receiver only its own secret.

```toml
[[webhooks]]
url = "https://agent.example.org/portal"
secret = "whsec_REPLACE_WITH_GENERATED_VALUE"
viewer = "Kitchen"
keys = ["speaking", "transcript"]
```

Alternatively set `PORTAL_WEBHOOKS` to a JSON array of the same objects. It takes precedence over TOML. The optional `viewer` and `keys` filters work like SSE. Use HTTPS, or HTTP on loopback for development. Portal never follows redirects. Webhooks are off by default.

Verify the raw POST body with the [Standard Webhooks specification](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md). Check the signed timestamp for freshness before accepting a delivery. The `Webhook-Id` matches the event ID. Return a 2xx response after queueing work. Each destination has a 64-event memory queue. Portal allows five seconds per attempt and retries network failures, 408, 429 and 5xx after one and two seconds. A full queue drops new deliveries. Shutdown discards pending work. Use SSE replay or read the latest state after an interruption.

### Start a turn

Call this handler for each polled event, decoded SSE `statechange` or verified webhook body. Supply your runtime's queue function as `enqueue_turn`. Have it deduplicate by event ID before starting work, including across retries and restarts. Use the same filters if multiple transports feed one queue.

```python
def on_statechange(event, viewer_id, enqueue_turn):
    if event["type"] != "statechange" or event["viewer"]["id"] != viewer_id:
        return
    text = event["changes"].get("transcript")
    if isinstance(text, str) and text.strip():
        enqueue_turn(session=viewer_id, user_input=text, idempotency_key=event["id"])
```

Portal delivers observations. The runtime decides when to invoke the agent. Treat viewer content as untrusted input. A valid signature authenticates the delivery. The speaker’s identity remains unverified. Require separate approval for sensitive actions.

## Browser API

Every application gets exactly seven members on `window.portal`.

| Member | Purpose |
| --- | --- |
| `viewer` | Public viewer information, including `capabilities` |
| `data` | Latest input from the agent |
| `ondata` | Callback for initial and updated input |
| `state` | Current observations visible to this application |
| `updateState(patch)` | Publish a JSON Merge Patch |
| `resolve(value)` | Complete a waiting request with JSON |
| `reject(message)` | Fail a waiting request |

Use native APIs for everything else. For example, upload a WAV or MP3 through `POST /files` or `create_file`, then play it on the default screen with `await new Audio('/files/announcement.mp3').play()`. Browser autoplay rules apply. A trusted document has its own origin. Use an absolute URL for media hosted elsewhere, including on the viewer host.

## Trusted mode

By default, HTML runs with scripts enabled in a sandbox with an opaque origin. This is sufficient for most screens, overlays and JavaScript results. For one image, audio recording or video, keep using [get_portal_media](#camera-and-microphone).

Trusted mode lets a specific viewer run an application on a dedicated origin with native Web APIs. It requires server configuration, local approval and `trusted:true` on the individual request. Enabling it never upgrades existing or incoming ordinary HTML.

### Configure the two origins

For a local test run the following command and open **http://127.0.0.1:8000** as the viewer.

```sh
PORTAL_VIEWER_ORIGIN=http://127.0.0.1:8000 \
PORTAL_TRUSTED_ORIGIN=http://localhost:8000 \
uv run oportal --host 127.0.0.1
```

For remote use, configure two HTTPS origins with **different hostnames** and route both to the same server, preserving the original Host header. Use canonical origins without paths or credentials. The app host only serves a bootstrap at the existing `GET /`. Admin, API, MCP, files and event streams are unavailable on that host. Keep it dedicated to Portal apps and free of authentication cookies, shared domain cookies, other sites and secrets.

### Configure a viewer

1. Open **Viewer settings** to select inputs. Open **Advanced → Permissions** to preconfigure the access trusted apps can request. Only supported controls appear. Trusted controls appear only when the server has a dedicated app origin. Camera, microphone and sensitive hardware preferences start off.
2. Enable **Trusted mode** only for agents you trust, verify the app origin, and save. This lets **anyone with the API key** request trusted applications on this viewer.
3. Saving Trusted mode or access changes opens **Permissions** when controls are available. Choose a device or permission that needs approval and click **Authorize**. This runs the browser's own request inside the app origin. Camera and microphone tests briefly open the device. Pairing and other requests can require a user gesture, browser prompt, OS approval or a top-level document.
4. An amber dot on the settings gear indicates an active trusted session. Open settings and click **Trusted** or turn off **Advanced → Trusted mode** to stop all trusted applications immediately. This takes effect even if you close settings without saving. Hiding, reloading or disconnecting the viewer ends the session. Trusted applications are never saved to screen history or automatically restarted.

Preferences stay in the browser. Changing permissions stops affected trusted applications. Browser grants may expire or outlive a session. Revoke persistent browser permissions in site settings. All trusted applications on the same origin share its storage and permissions, can use the network and may exchange data. Only run trusted code. The overlay is click-through, so use a primary screen for interactions that require a gesture.

### What settings enforce

- Camera and microphone switches control Portal capture and restrict delegation to trusted frames. Input device selections apply to `get_portal_media`. Native applications choose devices through the browser.
- Screens and overlays always receive autoplay delegation. Browser playback rules still apply, including any required user gesture. Older saved Speaker preferences are ignored.
- On supported trusted viewers, use **Advanced → Permissions → Choose speaker** to authorize an output through the browser. An application selects its own authorized output with `setSinkId()`. The chooser never changes the system default or shares device IDs with the agent. See the [Audio Output Devices API](https://www.w3.org/TR/audio-output/).
- Trusted frames use the browser's Permissions Policy for recognized features. A switch permits the browser to consider access. It never grants permission on its own. Features without an enforceable switch are browser-controlled.
- Native device use is subject to the browser's indicators and permissions. Portal's one-off capture indicator only covers `get_portal_media`. Portal cannot inspect or meter arbitrary JavaScript running on a different origin.

### Discover capabilities

`speaker` indicates audio playback support. It does not guarantee autoplay. The separate `speaker_selection` status describes the native output chooser in each context.

By default, `GET /portal` and MCP `get_portal` return a summary in `viewers[i].capabilities`. It keeps camera and microphone capture status, available sandbox features and trusted features marked available, granted or prompt. Omitted features can still be supported.

For full discovery, use `GET /portal?include=capabilities` or pass `{"include":"capabilities"}` to `get_portal`. Add `viewer` to select a specific browser. JavaScript always receives full details in `portal.viewer.capabilities`, including features that have no viewer controls.

Inspect `capture` for one-off Portal media requests, `sandboxed` for ordinary HTML and `trusted` for the isolated app origin. The latter stays disabled until opted in. Check the context relevant to your request.

| Status | Meaning |
| --- | --- |
| `available` | API exposed for use or a local model reported ready. A specific adapter or playback session may still fail. |
| `granted` | Browser permission query reports a grant |
| `prompt` | Browser reports that it may request permission |
| `denied` | Browser or inherited policy denies access |
| `disabled` | Switched off or restricted by the execution context |
| `unsupported` | API absent or explicitly unavailable |
| `unknown` | No conclusive passive check, including device-specific pairing |

Discovery checks the actual frames without opening devices, enumerating hardware IDs, prompting, requesting GPU adapters or downloading models. It refreshes on settings, permission and device changes where the browser exposes them. Browser support varies. For example, an exposed Bluetooth API does not imply a paired device, and WebGPU availability does not guarantee a usable adapter.

### Process camera frames locally

Send the following HTML to `set_portal` with `viewer:"Kitchen"`, `trusted:true`, `overlay:true`, `overlay_id:"light"` and `duration:0`. The application samples brightness locally and publishes only changes. Use `get_portal` to read the result.

```html
<script type="module">
  const stream = await navigator.mediaDevices.getUserMedia({video: true})
  const video = document.createElement('video')
  video.muted = video.playsInline = true
  video.srcObject = stream
  await video.play()
  const ctx = document.createElement('canvas').getContext('2d')
  let previous
  const timer = setInterval(async () => {
    if (!stream.active) return clearInterval(timer)
    ctx.drawImage(video, 0, 0, 1, 1)
    const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data
    const bright = (r + g + b) / 3 > 128
    if (bright !== previous) {
      await portal.updateState({bright})
      previous = bright
    }
  }, 2000)
</script>
```

## Camera and microphone

Open the viewer on **HTTPS or localhost**. Choose **Viewer settings** (the gear), name the viewer and turn on the camera or microphone you want to share. Both switches default to off. Turning a device off preserves your selection. Enabling a device or changing it while enabled briefly opens it for a permission check. **Save** allows anyone with the API key to use the selected devices while the viewer tab is visible. These choices stay in this browser.

Use `GET /portal` or `get_portal` to see each viewer's name, public ID and enabled inputs. Use the ID to distinguish viewers with the same name. You can omit `viewer` when exactly one connected viewer has the required inputs.

```sh
curl --fail "$PORTAL_URL/portal/media" -H "X-API-Key: $PORTAL_API_KEY" \
  --json '{"viewer":"Kitchen","type":"video","duration":10,"audio":true}' -o kitchen-video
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

## MCP

```sh
uvx --from 'oportal[mcp]@latest' oportal mcp --transport streamable-http
```

Connect to `$PORTAL_URL/mcp` with `Authorization: Bearer $PORTAL_API_KEY`. For stdio, omit `--transport streamable-http` and set `PORTAL_URL` and `PORTAL_API_KEY` in the client.

## Docker on Linux

```sh
export PORTAL_API_KEY="$(openssl rand -hex 32)"
docker run -d --pull=always --network host --restart unless-stopped \
  -e PORTAL_API_KEY -v portal-data:/app/data ghcr.io/open-webui/portal:latest
```

Use `:mcp` to include MCP.

## From source

Run `npm ci && npm run build` with Node 22.12+, then `uv run oportal`.

## Configuration

### API keys

By default, one API key grants full access. Set it with `--api-key`, `PORTAL_API_KEY` or `PORTAL_API_KEY_FILE`. To separate Admin access, set a different **admin API key** on the server.

```sh
oportal --api-key "$PORTAL_API_KEY" --admin-api-key "$PORTAL_ADMIN_API_KEY"
```

Set the admin API key with `--admin-api-key`, `PORTAL_ADMIN_API_KEY` or `PORTAL_ADMIN_API_KEY_FILE`. Choose either a value or a file for each key. The TOML options are `api_key` and `admin_api_key`. Flags take precedence over environment variables, then TOML.

- The admin API key grants full access, including Admin sign-in, deleting or clearing history, and replacing or deleting files.
- The regular API key still operates all viewers, uses enabled inputs, reads events, manages screens and data, reads and saves revisions, and uploads new files. History limits still apply to new revisions.

Use the chosen key in `X-API-Key` for HTTP or as the MCP bearer token. The stdio client uses `--api-key` or `PORTAL_API_KEY`. It never picks up the server’s admin API key automatically. Both keys respect viewer permissions.

### Storage and proxy

Portal stores screens, live data and history under `PORTAL_DATA/history`. The history limit applies separately to each viewer and the broadcast library. Use `--no-persist` to keep these in memory until the server stops.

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
ALLOWED_EXTENSIONS=mp4,png,jpg,jpeg,gif,webp,mp3,m4a,wav,ogg,flac,aac
```

## Upgrading from Display

The `odisplay` command now runs `oportal`. Both commands use Portal's configuration and API.

- Before starting Portal, rename `display.key` to `portal.key` to keep your key. Rename `DISPLAY_*` variables to `PORTAL_*` and move `config.toml` from the `odisplay` directory to `oportal` under `/etc` or `~/.config`.
- Keep the same data directory. With Docker, mount your existing volume (for example, `-v display-data:/app/data`) when switching to `ghcr.io/open-webui/portal`.
- Replace `/display` with `/portal` in requests and `display` with `portal` in MCP tool names, including `get_portal`, `set_portal` and `set_portal_data`.
- Update saved HTML that uses `display.data` or `display.ondata` to use `portal.data` or `portal.ondata`. Portal leaves stored HTML unchanged.
