# Portal guide

[Quickstart](README.md) · [API reference](http://localhost:8000/docs) · [Changelog](CHANGELOG.md)

The examples use `PORTAL_URL` for the server and `PORTAL_API_KEY` for the caller’s [API key](#api-keys).

<a id="viewer-pairing"></a>

## Pair a device

Devices were called viewers up to 0.6. Requests that still use `viewer` or `/admin/viewers` keep working.

Open Portal on the device. In [Admin → Devices](http://localhost:8000/admin#devices), compare the six digits on screen, keep or edit the suggested name and click **Approve**. There’s nothing to type on the device. A request disappears within about 20 seconds of closing the browser. Otherwise, it expires after five minutes and refreshes automatically. Use **Deny** for an unexpected request.

- Before approval the browser can only see the pairing screen. A paired browser reconnects using an HTTP-only cookie. Tabs in the same browser profile share the device. Clearing site data requires approval again.
- In **Device settings**, edit **Device name** and choose **Save**. A paired browser can rename only itself. In **Admin → Devices**, choose **⋯ → Edit**, enter the new name and select **Save**. Press Escape to cancel.
- The name updates across connected tabs and Admin. Saved screens and API key assignments stay with the device ID. **Delete** disconnects the browser, removes it from all API keys and permanently deletes its screens, drafts and data. Broadcast screens, shared uploads and other devices are unaffected.
- Upgrading from 0.3 requires one approval per browser. Keep its site data and the server’s history directory to restore the old library when prompted.
- On a trusted network, open `http://<server-ip>:8000` to pair and display content. HTTP sends device cookies and content in cleartext. Use [HTTPS](#https-on-another-device) on shared networks. Outside localhost, HTTPS enables the browser’s [screen wake lock](#keep-the-screen-awake), camera and microphone APIs. Switching from HTTP to HTTPS requires pairing again.
- Behind a TLS proxy, preserve `Host`, set `X-Forwarded-Proto: https` and set `PORTAL_FORWARDED_ALLOW_IPS` to the trusted proxy IP addresses. Use a dedicated hostname for Portal.
- For an isolated kiosk network, `PORTAL_REQUIRE_APPROVAL=false` enables open viewing and stores device names locally. Anyone who can reach the server can then receive broadcasts and linked media. Scoped keys alone cannot protect open devices.

## Keep the screen awake

For a dedicated display, you can keep the screen on from the device itself, even over HTTP. These settings apply to all apps.

- **iPhone or iPad** — Open [Settings → Display & Brightness → Auto-Lock](https://support.apple.com/guide/iphone/iph7117338a8/ios) and choose **Never** if available.
- **Android** — For a plugged-in display, enable [Developer options → Stay awake](https://developer.android.com/studio/debug/dev-options). On battery, search Settings for **Screen timeout** and choose a longer interval.

On `localhost` or HTTPS, Portal automatically requests a [screen wake lock](https://developer.mozilla.org/en-US/docs/Web/API/Screen_Wake_Lock_API) while the tab is visible, even on the standby clock. Fullscreen is optional. Low battery or power-saving mode may override the request.

## HTTPS on another device

Use HTTPS for automatic wake lock, camera or microphone access on another device. Set it up before pairing to avoid pairing twice.

Run the proxy and Portal on the same computer. Stop the demo first. In the same folder, set `PORTAL_ADMIN_API_KEY` and `PORTAL_API_KEY` to [two different private keys](#server-keys). Adjust port `8000` throughout if needed.

```sh
PORTAL_FORWARDED_ALLOW_IPS=127.0.0.1 uvx oportal@latest --host 127.0.0.1 --port 8000 \
  --admin-api-key "$PORTAL_ADMIN_API_KEY" --api-key "$PORTAL_API_KEY"
```

- **Both devices use Tailscale?** Run `tailscale serve 8000` in a second terminal. Open the HTTPS link it prints on your other device. [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve) keeps the link private to your Tailscale network.
- **Want a browser-only link?** Protect a dedicated hostname with [Cloudflare Access](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/choose-application-type/), then route it through a [named Cloudflare Tunnel](https://developers.cloudflare.com/tunnel/get-started/) to `http://127.0.0.1:8000`. Keep the original Host header. [Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/) lack the server-sent events Portal uses for live updates.

Open the HTTPS link and [pair the browser](#pair-a-device). If `Kitchen` is already taken, choose a new name and use it in your requests. Local agents can keep using `http://localhost:8000` with the new agent key.

## Fullscreen and installation

Tap the gear at the top right of a running screen and choose **Enter fullscreen** or **Exit fullscreen**. Tap the screen to reveal the gear if it’s hidden. The change takes effect immediately. On the standby clock, use the expand icon.

On Android, open the device over HTTPS in Chrome. Choose **⋮ → Install and create shortcut → Install** and launch **Portal** from the home screen. The app requests fullscreen at launch. Browsers that manage fullscreen themselves may hide the toggle or open a standalone window instead.

FastAPI serves `/manifest.webmanifest`. The app opens at `/viewer/` on the same origin and uses the usual pairing flow. Admin stays outside the app’s scope. Keep the server reachable while using Portal.

## Screens and overlays

To show **Hello, Kitchen!** on a paired screen named `Kitchen`, send its name and HTML to `POST /portal`.

```sh
curl --fail "$PORTAL_URL/portal" -H "X-API-Key: $PORTAL_API_KEY" \
  --json '{"device":"Kitchen","content":"<h1>Hello, Kitchen!</h1>"}'
```

You can send the same JSON to MCP `set_portal`. Add `"duration":10` to clear after ten seconds, or send `{"content":null}` to clear immediately. Manage saved screens in [Admin](http://localhost:8000/admin) with your [API key](#api-keys).

- `GET /portal` or `get_portal` lists connected screens with their capabilities, active overlay IDs and state, plus every [device without a screen](#devices-without-a-screen). Use `device` to inspect one device's screen.
- Add `"device":"Kitchen"` to target a unique name or use its public ID. Portal remembers each browser by ID, even after a rename.
- Send `"tag":"kitchen"` instead of `device` to reach [every device with that tag](#tags).
- Omit `device` and `tag` to replace or clear **all authorized screens**, including offline devices. Only an unrestricted key or an admin can change the default for new connections. A targeted clear or expiry leaves just that device blank until its next screen or broadcast.
- Overlays appear above the screen, accept no clicks and leave the underlying page running. They only go to connected devices. The default lifetime is 10 seconds. Set `duration` to zero to keep one until stopped, replaced or disconnected.

### Tags

Use a tag to reach several devices together, such as everything in the kitchen or downstairs. In **Admin → Devices**, choose **⋯ → Edit**, type a tag and press Enter.

```sh
curl --fail "$PORTAL_URL/portal" -H "X-API-Key: $PORTAL_API_KEY" \
  --json '{"tag":"kitchen","content":"<h1>Dinner’s ready</h1>"}'
curl --fail "$PORTAL_URL/portal/state?tag=kitchen" -H "X-API-Key: $PORTAL_API_KEY" --json '{"dinner":"ready"}'
```

- `set_portal`, `set_portal_state` and `get_portal` accept `tag`. Over HTTP, `set_portal_state` and `get_portal` take it in the query, like `device`. Everything else works on one device.
- State also reaches tagged [devices without a screen](#devices-without-a-screen). Screens skip them.
- Each device keeps its own copy of the screen and state. Use a [store](#shared-stores) for data that should stay the same on all of them.
- A key only reaches the tagged devices it’s assigned. A tag that matches none of them returns `404`, and nothing changes.
- Agents see each device’s `tags` in `get_portal` but can’t change them. Capitals don’t matter. A device can have 16 tags of up to 32 characters.

### Saved screens

Portal restores each device’s screen and the state agents gave it after a reload or restart. Timers keep their original deadlines. You can update a saved device while it is offline. Its `get_portal` response has an empty `devices` list until it reconnects. An unknown device returns `404` and an ambiguous name returns `409`.

In [Admin](http://localhost:8000/admin), the sidebar lists the **Broadcast** library and each device's own history in collapsible sections. Each section shows the latest 10 screens and anything on display. Choose **Show more** for older ones, or **+** to create a screen there. A device following the broadcast shows that screen as a read-only preview. Publishing a broadcast replaces individual screens and resets state while keeping their histories.

To use one device’s screen everywhere, choose **Show on all devices** or drag it onto **Broadcast**. Confirm to copy it to the Broadcast library and show it. To copy a screen to one device, drag it from any section onto that device’s. State and stores are not copied.

Every history operation accepts the same optional `device` query parameter or MCP argument. Use the same device when listing, saving, reading, renaming, showing or deleting revisions. Omitting it selects the broadcast library for unrestricted callers or the sole assigned library for a single-device key. Multi-device keys must select a device. Showing a revision restarts its duration with empty state.

```sh
curl "$PORTAL_URL/portal/history?device=Kitchen" -H "X-API-Key: $PORTAL_API_KEY"
curl -X POST "$PORTAL_URL/portal/history/$REVISION_ID?device=Kitchen" -H "X-API-Key: $PORTAL_API_KEY"
```

### Overlays

Send a named overlay to one device.

```json
{
  "device": "Kitchen",
  "overlay": true,
  "overlay_id": "timer",
  "duration": 0,
  "content": "<output id='time'></output><script>portal.onstate = state => document.querySelector('#time').textContent = state.remaining</script>"
}
```

Update it without reloading. HTTP routing goes in the query string so the body can use any field names.

```sh
curl "$PORTAL_URL/portal/state?device=Kitchen&overlay_id=timer" \
  -H "X-API-Key: $PORTAL_API_KEY" --json '{"remaining":"4:32"}'
```

The equivalent MCP arguments for `set_portal_state` are `{"device":"Kitchen","overlay_id":"timer","state":{"remaining":"4:32"}}`. Omit `overlay_id` to update the screen, or use an empty string for the unnamed overlay. See [Shared state](#shared-state).

Reuse an overlay ID to replace it. Send `{"device":"Kitchen","overlay":true,"overlay_id":"timer","content":null}` to remove it. Omitting `overlay_id` addresses the unnamed overlay. Older callers of `set_portal` may use `id` as an alias. Each device supports 16 overlays. You can also stop them in **Device settings → Advanced → Active overlays**.

## Screens without a browser

Portal can draw a screen on the server and hand it out as a picture, for devices that only show images. Agents use it like any other device. State, stores and the standby clock all work.

This needs Chromium on the server:

- **Docker** — Use `ghcr.io/open-webui/portal:chromium` instead of `:latest`. Keep the same volume and settings.
- **uvx** — Portal finds an installed Chrome or Chromium on macOS and Linux. Run `uvx 'oportal[cast]@latest'` to include Google Cast support.

In **Admin → Devices**, choose **Add device**.

| Device | What to do |
| --- | --- |
| ESP32, e-ink display or photo frame | Choose **Image link**, set its size and copy the link into the device. |
| Chromecast, Google TV or Nest Hub | Pick it under **Google Cast** and choose **Show Portal**. |

Portal must be on the same network as a Cast device to find it. In Docker, that needs `--network host`. If someone opens another app on it, Portal stops casting. To bring it back, or after restarting Portal, choose **⋯ → Show Portal**.

These screens are still pictures, so they have no sound, video, camera or microphone, and animation looks choppy. In `get_portal`, agents see `"image": true`. A short overlay can disappear before a slow device asks for its next picture. Up to eight screens can be active at once. Portal stops drawing a screen after two minutes without a request, and shows it as offline until the next one. A Cast device is online only while Portal is showing on it.

### Image links

```sh
curl -o screen.jpg 'http://<server>:8000/screen/<secret>.jpg'
```

Change `.jpg` to `.png` for PNG. Send the last `ETag` as `If-None-Match` to get `304` when nothing changed. Add `?wait=30` to hold the request for up to 30 seconds until the picture changes.

Anyone with the link can see that screen, but not control it or open anything else. Portal stores only its hash. **⋯ → New link** replaces it and stops the old one.

With **Touch and buttons** on, a device can also send input:

```sh
curl 'http://<server>:8000/screen/<secret>/input' -H 'Content-Type: application/json' -d '{"type":"pointer","x":0.4,"y":0.7}'
```

Pointer positions run from 0 to 1 across the picture. Use `{"type":"key","key":"Enter"}` for arrows, `Enter`, `Escape`, `Tab` and `Backspace`, or `{"type":"text","text":"hello"}` to type.

### ESP32 with ESPHome

Add this to a device whose display already works in [ESPHome](https://esphome.io/components/online_image/). Create the link at the display’s exact size. Displays larger than 320×240 usually need a board with PSRAM.

```yaml
http_request:
  verify_ssl: false # For http:// links.

online_image:
  - id: portal
    url: "http://<server>:8000/screen/<secret>.jpg"
    format: JPEG
    type: RGB565
    update_interval: 5s
    on_download_finished:
      - component.update: my_display

display:
  - id: my_display
    # Keep your board's display settings here.
    update_interval: never
    lambda: |-
      it.image(0, 0, id(portal));
```

Use a much longer `update_interval` for e-ink or batteries. Don’t add `?wait` here, because it would pause the device.

### How Portal protects the server

Agents write these pages, and here they run on your server instead of a tablet.

- They can load public addresses only. To allow devices on your network, such as a camera, set `PORTAL_SCREENS_ALLOW_PRIVATE=true`. This also exposes other private services the server can reach.
- In `:chromium`, Chromium runs as a separate user that can’t read Portal’s data or keys. Docker’s default settings block Chromium’s own sandbox. Portal uses it when your container allows it.
- `:chromium` can’t draw with `--security-opt no-new-privileges`, because it could not switch users.
- Set `PORTAL_CHROMIUM` to use a specific Chromium program. Outside Docker, it runs as the same user as Portal, with its sandbox on.

## Devices without a screen

Buttons, sensors, lights and scripts can share state with your agents using a device key. In **Admin → Devices**, choose **Add device → No screen**, name it and copy the key.

Send what changed. Your agents get it as a [state change](#wake-an-agent-on-state-changes).

```sh
curl "$PORTAL_URL/portal/state" -H "X-API-Key: $DEVICE_KEY" --json '{"presses":6}'
```

Read what agents have set for it.

```sh
curl "$PORTAL_URL/portal" -H "X-API-Key: $DEVICE_KEY"
```

An agent sets it by name or [tag](#tags), with `set_portal_state` or its own key.

```sh
curl "$PORTAL_URL/portal/state?device=Bedside%20button" -H "X-API-Key: $PORTAL_API_KEY" --json '{"light":"amber"}'
```

- Sending the same value again is not a change. Count button presses instead of sending `true` each time.
- Send values worth acting on, such as `"door":"open"`, rather than every raw reading. Portal keeps the latest 128 changes across all devices.
- A device can send 10 updates per second, with bursts of 20, and hold 64 KiB of state. State survives restarts.
- A device key can only read and change its own device’s state. It can’t see HTML, other devices, history, files or stores, and doesn’t work over MCP.
- To add a button to a tablet, choose **⋯ → Add key** on the tablet. They share state, so the page updates when the button is pressed. Showing a new screen resets that state.
- Showing HTML on a device without a screen returns `409`. Broadcasts and updates to every device skip it.

### ESP32 button and light with ESPHome

This counts presses in flash, so a restart never repeats one, and checks for a new light color every two seconds. Change the pins for your board. We haven’t tested it on hardware yet.

```yaml
http_request:
  verify_ssl: false # For http:// links.

globals:
  - id: presses
    type: int
    restore_value: true

binary_sensor:
  - platform: gpio
    pin: { number: GPIO9, inverted: true, mode: INPUT_PULLUP }
    filters: [delayed_on: 20ms]
    on_press:
      - globals.set: { id: presses, value: !lambda "return id(presses) + 1;" }
      - http_request.post:
          url: http://<server>:8000/portal/state
          request_headers: { X-API-Key: !secret portal_key, Content-Type: application/json }
          json: |-
            root["presses"] = id(presses);

light:
  - platform: esp32_rmt_led_strip
    id: lamp
    pin: GPIO8
    num_leds: 1
    chipset: ws2812
    rgb_order: GRB

interval:
  - interval: 2s
    then:
      - http_request.get:
          url: http://<server>:8000/portal
          request_headers: { X-API-Key: !secret portal_key }
          capture_response: true
          on_response:
            - lambda: |-
                json::parse_json(body, [](JsonObject root) -> bool {
                  std::string color = root["state"]["light"] | "off";
                  auto call = id(lamp).make_call();
                  call.set_state(color != "off");
                  if (color == "amber") call.set_rgb(1.0, 0.5, 0.0);
                  if (color == "green") call.set_rgb(0.0, 1.0, 0.0);
                  if (color == "red") call.set_rgb(1.0, 0.0, 0.0);
                  call.perform();
                  return true;
                });
```

## Shared stores

A store is one JSON object that agents and screens share. It outlives screens, syncs live to every attached screen and needs no agent running. Agents create stores as they need them, or you can in **Admin → Stores**. The server key can already use every store. For other keys, choose [store access](#store-access) in **Admin → API Keys**.

Send only what changes, at any depth. The rest stays.

```sh
curl -X PATCH "$PORTAL_URL/stores/Shopping" -H "X-API-Key: $PORTAL_API_KEY" --json '{"milk":{"qty":2},"bread":null}'
curl "$PORTAL_URL/stores/Shopping" -H "X-API-Key: $PORTAL_API_KEY"
```

| HTTP | MCP tool | Purpose |
| --- | --- | --- |
| `GET /stores` | `list_stores` | List the stores this key can use, with each `rev` and who last changed it |
| `POST /stores` | `create_store` | Create a store from a `name` and optional starting `data` |
| `GET /stores/{store}` | `get_store` | Read the whole object, or some of it with `key` |
| `PATCH /stores/{store}` | `update_store` | Merge changes. Over MCP, pass them as `data`. |

- Use a store's name or its ID, which survives renames. Names are unique, ignoring case. Creating one that is taken returns `409`, even if the key cannot see that store.
- Updates follow the same rules as [shared state](#shared-state). Objects merge, arrays replace, and null removes a key. A store cannot hold null as a value.
- Changes to different fields never overwrite each other. When two callers write the same field, the last one wins.
- Arrays replace in full, so two callers adding to one array can lose an entry. Give each entry its own key instead, such as `{"x7f2": {"name": "Milk", "added": 1798416000}}`, and sort by `added` when order matters.
- For a large store, read only some top-level keys with `?key=milk&key=bread`, or a `key` array over MCP.
- To wait for a change, pass the last `rev` as `since`. The request returns the latest data on change or after `timeout` (default 30 seconds, maximum 60). Over HTTP, `rev` is in the `ETag` header without its quotes, along with `X-Updated-At` and `X-Updated-By`. Over MCP, take it from `list_stores` before reading, so no change is missed.
- To guard an update, pass `rev`. If the store has changed since, Portal returns `409` and writes nothing.
- A store holds up to 10 MiB. Set `MAX_STORE_MIB` to change this. Larger updates return `413`. One update from a screen can be up to 128 KiB.
- Every change rewrites the store and attached screens read all of it again. Use one store per topic, keep stores that screens use small, and keep logs and sensor history elsewhere.

### Browse and edit in Admin

Open a store in **Admin → Stores** to see its top-level keys. The list updates live as agents and screens make edits. Select an item to edit its JSON, or choose **Add item**. If someone else changes an item while you’re editing it, choose **Use latest** or **Keep mine** before saving. Rename or delete the store itself from **⋯** in the list of stores.

### Use a store on a screen

Attach stores when you show HTML on one paired device. The page only sees the alias you choose.

```json
{"device": "Kitchen", "content": "<h1>…</h1>", "stores": {"shopping": {"id": "Shopping", "access": "write"}}}
```

```js
const list = portal.stores.shopping
list.onchange = data => show(data)              // {milk: {qty: 2, done: false}}
await list.update({ milk: { done: true } })
```

- `data` is the latest object. It is empty until the store loads.
- `onchange` runs once the store has loaded, then after every change from any screen or agent, including this page's own. Don't call `update()` from it unconditionally.
- `update(patch, {rev})` resolves with the new data. `rev` is optional. Errors carry the HTTP `status`. One update from a screen is limited to 128 KiB.
- `access` is `read` or `write`. It defaults to `read`. An agent cannot attach more access than its own key has. Changing or revoking that key applies to its running screens immediately.
- Anyone who can touch the screen can use its stores. Treat data written by a device as untrusted input.
- Attachments survive reloads and restarts. Showing a saved screen again detaches its stores unless you pass `stores` in the request. **Show** in Admin keeps the device’s current stores attached. Broadcasts, overlays, trusted applications and devices without approval cannot use stores.

## Results and observations

Use `wait` on a single device to get one JSON result from a screen or overlay through the original `set_portal` call.

```json
{
  "device": "Kitchen",
  "overlay": true,
  "overlay_id": "check",
  "wait": true,
  "timeout": 5,
  "content": "<script>portal.resolve({language: navigator.language})</script>"
}
```

This returns a response such as `{"result":{"language":"en-US"}}`. Use `portal.reject(message)` for errors. The first result wins. A waiting overlay closes on completion, rejection, timeout or caller disconnect. A primary screen remains displayed. The timeout defaults to 30 seconds, up to 120. Explicit duration still applies. With `wait` omitted, the response stays `{"ok":true}`.

## Shared state

`portal.state` is one JSON object that agents and the page both read and write. Use it for what is happening on a screen now, and [stores](#shared-stores) for data to keep and share.

An agent sends only the fields to change with `set_portal_state` or HTTP.

```sh
curl "$PORTAL_URL/portal/state?device=Kitchen" \
  -H "X-API-Key: $PORTAL_API_KEY" --json '{"temperature":24,"alert":null}'
```

The page reads it and publishes its own values.

```js
portal.onstate = state => document.querySelector('#temp').textContent = state.temperature
await portal.updateState({ occupancy: 2 })
```

- Updates follow [JSON Merge Patch](https://www.rfc-editor.org/rfc/rfc7396). Objects merge, arrays replace, and null removes a field.
- `portal.onstate` runs when you set it, if there is state, and after every agent update. It does not run for the page's own `updateState()`, which resolves with the new state. Several quick updates can arrive as one call with the latest state.
- Omit `device` and `tag` to update every authorized screen. Each keeps its own copy, so a targeted update can give one device different values for the same broadcast HTML.
- Values from an agent stay with the screen and survive restarts. Values from the page clear when it stops or its device disconnects. State on overlays and trusted applications stays in memory only.
- When both set the same field, the latest write wins. If the page's value then clears, the agent's last value returns.
- Showing new HTML starts with empty state.

The agent reads `state` from `get_portal({device:"Kitchen"})`. `devices[0].state` also includes overlays. To wait for a change, pass the previous response's `revision` as `since` with the same device selection. The server returns the latest snapshot on change or timeout (default 30 seconds, maximum 60). Check `updated_at` for the last state change. Intermediate values can be overwritten.

Applications on the same device can read what the others publish with `updateState()`, except that sandboxed applications cannot read trusted ones. An application owns the top-level fields it publishes until they are removed. Another application publishing the same field gets a `409`. Agent requests can read everything.

Limit `updateState()` to 10 calls per second per device, with bursts of 20. Published values are limited to 64 KiB in total. Individual device messages, including results, are limited to 128 KiB.

## Wake an agent on state changes

An application can call `portal.updateState({speaking:true})` when speech starts and `portal.updateState({speaking:false, transcript:"Turn on the light"})` when the transcript is ready. An agent runtime can poll, stream or receive a signed webhook. All three deliver the same event format.

```json
{
  "type": "statechange",
  "id": "88260cb4f3094c84a105d6fbacd59928",
  "revision": 1798416000000031,
  "timestamp": "2026-12-28T00:00:00.000031+00:00",
  "device": {"id": "acdf37964fe04fcbb3d5023b", "name": "Kitchen"},
  "changes": {"speaking": false, "transcript": "Turn on the light"}
}
```

Only changes made by the page or with a [device key](#devices-without-a-screen) produce events, so an agent never wakes itself with `set_portal_state`. Each changed top-level key carries its complete new value. When the application stops or the device disconnects, its values become null, or return to the agent's last value. Unchanged values produce no event. Clear a consumed transcript with `portal.updateState({transcript:null})` if the next utterance might be identical.

### Poll events over HTTP or MCP

`GET /portal/events` requires `X-API-Key` and returns JSON immediately. The read-only MCP tool `get_portal_events` returns the same page. Reading events leaves the buffer and device state unchanged.

```sh
curl --fail -G "$PORTAL_URL/portal/events" -H "X-API-Key: $PORTAL_API_KEY" \
  --data-urlencode device=Kitchen --data-urlencode key=transcript \
  --data-urlencode start_time=2026-12-28T00:00:00Z \
  --data-urlencode end_time=2026-12-28T00:05:00Z
```

Equivalent MCP arguments for `get_portal_events` are shown below.

```json
{
  "device": "Kitchen",
  "key": "transcript",
  "start_time": "2026-12-28T00:00:00Z",
  "end_time": "2026-12-28T00:05:00Z"
}
```

All filters are optional.

- `device` selects a public ID or name. Use a stable ID to follow renames. HTTP also accepts `target` as an alias.
- `key` selects top-level state keys. Repeat it in the URL or pass an array to MCP. Only matching keys appear in `changes`.
- `start_time` is inclusive and `end_time` is exclusive. Use RFC 3339 timestamps with a timezone. Encode a positive offset's `+` as `%2B`. When both are supplied, the end must be later than the start.
- `last_event_id` resumes after a previous page. Pass it with the same filters.

Each page contains `events` in publication order, `last_event_id` and `truncated`. Save the returned cursor even for empty pages. It advances past unrelated events and is null before any history exists. The cursor differs from the snapshot `revision` used by `get_portal`.

Portal keeps the latest 128 changes across all devices in memory. A restart clears them. If the cursor is missing from the buffer or the requested window overlaps evicted history, `truncated` is true. Retained matches are still returned. Refresh the current state with `get_portal` and deduplicate by event ID.

### Stream events over HTTP

```sh
curl -N --fail -H "X-API-Key: $PORTAL_API_KEY" -H "Accept: text/event-stream" \
  "$PORTAL_URL/portal/events?device=Kitchen&key=speaking&key=transcript"
```

SSE starts live by default. Supplying either time bound replays the retained portion of that window. The stream continues until `end_time` or disconnect. Resume with the last processed SSE `id` in the [Last-Event-ID header](https://html.spec.whatwg.org/multipage/server-sent-events.html#last-event-id). The same device, key and time filters apply. A `reset` event signals a gap before retained matches are replayed.

Existing clients can continue using `/events?agent=true&target=Kitchen` with the API key. With pairing enabled, the legacy broadcast stream requires an admin key and `/events?viewer=true` requires a paired browser cookie. Keep the API key out of browser applications and URLs.

### Outgoing webhooks

Add one entry per destination to `~/.config/oportal/config.toml` or a file passed with `--config`. Generate a separate signing secret for each destination with `printf 'whsec_' && openssl rand -base64 32`. Protect this file and give each receiver only its own secret.

```toml
[[webhooks]]
url = "https://agent.example.org/portal"
secret = "whsec_REPLACE_WITH_GENERATED_VALUE"
device = "Kitchen"
keys = ["speaking", "transcript"]
```

Alternatively set `PORTAL_WEBHOOKS` to a JSON array of the same objects. It takes precedence over TOML. The optional `device` and `keys` filters work like SSE. Use HTTPS, or HTTP on loopback for development. Portal never follows redirects. Webhooks are off by default. They are configured independently of agent keys. Use device IDs to keep subscriptions tied to specific devices.

Verify the raw POST body with the [Standard Webhooks specification](https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md). Check the signed timestamp for freshness before accepting a delivery. The `Webhook-Id` matches the event ID. Return a 2xx response after queueing work. Each destination has a 64-event memory queue. Portal allows five seconds per attempt and retries network failures, 408, 429 and 5xx after one and two seconds. A full queue drops new deliveries. Shutdown discards pending work. Use SSE replay or read the latest state after an interruption.

### Start a turn

Call this handler for each polled event, decoded SSE `statechange` or verified webhook body. Supply your runtime's queue function as `enqueue_turn`. Have it deduplicate by event ID before starting work, including across retries and restarts. Use the same filters if multiple transports feed one queue.

```python
def on_statechange(event, device_id, enqueue_turn):
    if event["type"] != "statechange" or event["device"]["id"] != device_id:
        return
    text = event["changes"].get("transcript")
    if isinstance(text, str) and text.strip():
        enqueue_turn(session=device_id, user_input=text, idempotency_key=event["id"])
```

Portal delivers observations. The runtime decides when to invoke the agent. Treat device content as untrusted input. A valid signature authenticates the delivery. The speaker’s identity remains unverified. Require separate approval for sensitive actions.

## Browser API

Every application gets exactly seven members on `window.portal`.

| Member | Purpose |
| --- | --- |
| `device` | Public device information, including `capabilities` |
| `state` | Current [shared state](#shared-state) |
| `onstate` | Callback for state set by agents or other applications |
| `updateState(patch)` | Publish a JSON Merge Patch |
| `stores` | [Shared stores](#shared-stores) attached to this screen, by alias |
| `resolve(value)` | Complete a waiting request with JSON |
| `reject(message)` | Fail a waiting request |

Use native APIs for everything else. For example, as an administrator upload a WAV or MP3 through `POST /files` or `create_file`, then play it on the default screen with `await new Audio('/files/announcement.mp3').play()`. Browser autoplay rules apply. A trusted document has its own origin. Use an absolute URL for media hosted elsewhere, including on the device host.

## Trusted mode

By default, HTML runs with scripts enabled in a sandbox with an opaque origin. This is sufficient for most screens, overlays and JavaScript results. For one image, audio recording or video, keep using [get_portal_media](#camera-and-microphone).

Trusted mode lets a specific device run an application on a dedicated origin with native Web APIs. It requires server configuration, local approval and `trusted:true` on the individual request. Enabling it never upgrades existing or incoming ordinary HTML.

### Configure the two origins

For a local test run the following command and open **http://127.0.0.1:8000** as the device.

```sh
PORTAL_VIEWER_ORIGIN=http://127.0.0.1:8000 \
PORTAL_TRUSTED_ORIGIN=http://localhost:8000 \
uv run oportal --host 127.0.0.1
```

For remote use, configure two HTTPS origins with **different hostnames** and route both to the same server, preserving the original Host header. Use canonical origins without paths or credentials. The app host only serves a bootstrap at the existing `GET /`. Admin, API, MCP, files and event streams are unavailable on that host. Keep it dedicated to Portal apps and free of authentication cookies, shared domain cookies, other sites and secrets.

### Configure a device

1. Open **Device settings** to select inputs. Open **Advanced → Permissions** to preconfigure the access trusted apps can request. Only supported controls appear. Trusted controls appear only when the server has a dedicated app origin. Camera, microphone and sensitive hardware preferences start off.
2. Enable **Trusted mode** only for agents you trust, verify the app origin, and save. This lets **every agent assigned to this device** request trusted applications on this device.
3. Saving Trusted mode or access changes opens **Permissions** when controls are available. Choose a device or permission that needs approval and click **Authorize**. This runs the browser's own request inside the app origin. Camera and microphone tests briefly open the device. Pairing and other requests can require a user gesture, browser prompt, OS approval or a top-level document.
4. An amber dot on the settings gear indicates an active trusted session. Open settings and click **Trusted** or turn off **Advanced → Trusted mode** to stop all trusted applications immediately. This takes effect even if you close settings without saving. Hiding, reloading or disconnecting the device ends the session. Trusted applications are never saved to screen history or automatically restarted.

Preferences stay in the browser. Changing permissions stops affected trusted applications. Browser grants may expire or outlive a session. Revoke persistent browser permissions in site settings. All trusted applications on the same origin share its storage and permissions, can use the network and may exchange data. Only run trusted code. The overlay is click-through, so use a primary screen for interactions that require a gesture.

### What settings enforce

- Camera and microphone switches control Portal capture and restrict delegation to trusted frames. Input device selections apply to `get_portal_media`. Native applications choose devices through the browser.
- Screens and overlays always receive autoplay delegation. Browser playback rules still apply, including any required user gesture. Older saved Speaker preferences are ignored.
- On supported trusted devices, use **Advanced → Permissions → Choose speaker** to authorize an output through the browser. An application selects its own authorized output with `setSinkId()`. The chooser never changes the system default or shares device IDs with the agent. See the [Audio Output Devices API](https://www.w3.org/TR/audio-output/).
- Trusted frames use the browser's Permissions Policy for recognized features. A switch permits the browser to consider access. It never grants permission on its own. Features without an enforceable switch are browser-controlled.
- Native device use is subject to the browser's indicators and permissions. Portal's one-off capture indicator only covers `get_portal_media`. Portal cannot inspect or meter arbitrary JavaScript running on a different origin.

### Discover capabilities

`speaker` indicates audio playback support. It does not guarantee autoplay. The separate `speaker_selection` status describes the native output chooser in each context.

By default, `GET /portal` and MCP `get_portal` return a summary in `devices[i].capabilities`. It keeps camera and microphone capture status, available sandbox features and trusted features marked available, granted or prompt. Omitted features can still be supported.

For full discovery, use `GET /portal?include=capabilities` or pass `{"include":"capabilities"}` to `get_portal`. Add `device` to select a specific browser. JavaScript always receives full details in `portal.device.capabilities`, including features that have no device controls.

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

Send the following HTML to `set_portal` with `device:"Kitchen"`, `trusted:true`, `overlay:true`, `overlay_id:"light"` and `duration:0`. The application samples brightness locally and publishes only changes. Use `get_portal` to read the result.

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

Open the device on **HTTPS or localhost**. Choose **Device settings** (the gear) and turn on the camera or microphone you want to share. Both switches default to off. Turning a device off preserves your selection. Enabling a device or changing it while enabled briefly opens it for a permission check. **Save** allows agents with access to this device to use the selected devices while the device tab is visible. These choices stay in this browser.

Use `GET /portal` or `get_portal` to see each device's name, public ID and enabled inputs. You can omit `device` when exactly one connected device has the required inputs.

```sh
curl --fail "$PORTAL_URL/portal/media" -H "X-API-Key: $PORTAL_API_KEY" \
  --json '{"device":"Kitchen","type":"video","duration":10,"audio":true}' -o kitchen-video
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

Requests require an API key. A disabled input or cancelled capture returns `403`, an unavailable device or input returns `404`, and a busy or ambiguous device returns `409`. The size limit is 16 MiB per capture (`413`). Invalid options return `422` and timeouts return `504`.

## MCP

Portal serves MCP over **Streamable HTTP** at `/mcp` on the same port as the device and REST API. Start all three with `oportal` or `uvx oportal@latest`. Use `oportal --no-mcp` to disable MCP.

In Open WebUI, choose **Streamable HTTP** and use `http://localhost:8000/mcp` with your [agent API key](#api-keys) as the bearer token. Use a URL reachable from the Open WebUI server. For other HTTP clients, send `Authorization: Bearer $PORTAL_API_KEY` to `$PORTAL_URL/mcp`.

### Stdio

`oportal mcp` starts a stdio proxy to a running Portal server. In your MCP client, set `PORTAL_URL` to the server’s base URL without `/mcp` and `PORTAL_API_KEY` to the agent’s key. If you use uvx, configure the client to launch this command.

```sh
uvx oportal@latest mcp
```

Version 0.4.1 defaults to HTTP for `oportal mcp`. Use `oportal mcp --transport stdio` for clients that also run that version. To start the HTTP server explicitly, use `oportal` or `oportal mcp --transport streamable-http`.

## Docker on Linux

```sh
export PORTAL_API_KEY="$(openssl rand -hex 32)"
docker run -d --pull=always --network host --restart unless-stopped \
  -e PORTAL_API_KEY -v portal-data:/app/data ghcr.io/open-webui/portal:latest
```

Use `:chromium` for [screens without a browser](#screens-without-a-browser). Both `:latest` and `:mcp` serve MCP by default. To disable it, append `oportal --no-mcp` after the image name.

## From source

Run `npm ci && npm run build` with Node 22.12+, then `uv run oportal`.

## Configuration

### API keys

Keep your admin key private. In **Admin → API Keys**, select **Create key**, name the agent, choose its devices and store access, and optionally set an expiration. Copy the secret when it appears. Portal stores only its hash. You can edit assignments or revoke the key later.

Use `X-API-Key` for HTTP or a bearer token for MCP. For stdio, pass `--api-key` or set `PORTAL_API_KEY` in the client environment. Each agent can see and operate its assigned devices, including their history, data, state, events and enabled inputs. Agents sharing a device share those permissions. Only the device can enable camera, microphone or Trusted mode.

| Request without `device` | Scoped key behavior |
| --- | --- |
| Show, clear or update state | Apply to assigned devices only. Overlays reach connected devices. |
| `get_portal` | List assigned online devices. Return screen and state only for a single assignment. |
| History | Select the sole assigned device or return `409` when ambiguous. |
| Capture or wait for a result | Require one eligible connected device. |
| Poll or stream events | Return only events from assigned devices. |

Unassigned devices return `404`. Invalid, expired or revoked keys return `401`. Removing access stops the key’s active applications and captures on those devices. Reconnect event streams after editing a key. Removing all assignments grants no device access.

#### Store access

| Stores | API value | What the key can do |
| --- | --- | --- |
| **No access** | `{}` | Nothing. This is the default. |
| **Read all** | `"read"` | Read every store, including new ones |
| **Read, write and create** | `"write"` | Read and change every store, including new ones, and create stores |
| **Selected stores** | `{"<store-id>":"write"}` | Read, or read and write, each store you choose |

A key can have store access without any devices. Changes apply immediately, including to screens the key already put up. Only administrators can rename or delete stores.

### Server keys

| Server configuration | Access |
| --- | --- |
| Only `PORTAL_ADMIN_API_KEY` | Admin and scoped keys only. Portal ignores any existing `portal.key` and creates no new file. |
| Both keys | `PORTAL_ADMIN_API_KEY` manages Admin. A distinct `PORTAL_API_KEY` operates every device. |
| Only `PORTAL_API_KEY` | This key also signs in to Admin. |
| Neither key | The CLI reads or creates `portal.key` for single-key access. |

`PORTAL_API_KEY` and the admin key can create, read and change every store. Only administrators can rename or delete stores, approve devices, rename other devices, manage keys, delete history and manage the shared file library. Publishing new HTML that references shared files requires an admin key. Device settings still apply to administrators.

Use `--api-key`, `--admin-api-key`, the corresponding environment variables, or `PORTAL_API_KEY_FILE` and `PORTAL_ADMIN_API_KEY_FILE`. TOML options include `api_key`, `admin_api_key` and `require_approval`. Flags take precedence over environment variables, then TOML.

### Management API

Send the admin key in `X-API-Key`. These operations stay out of the agent tool list.

| Operation | Request |
| --- | --- |
| List pending and paired devices | `GET /admin/devices` |
| Approve a pending request | `POST /admin/devices` with `{"id":"<request-id>","name":"Kitchen"}` |
| Add a device with a key | `POST /admin/devices` with `{"name":"Bedside button"}`. Copy `key` from the response. |
| Add or replace a device’s key | `POST /admin/devices/{id}/key`. `DELETE` removes it from a device with a screen. |
| Rename or tag a device | `PATCH /admin/devices/{id}` with `name`, `tags` or both, such as `{"tags":["kitchen","downstairs"]}`. This replaces the device’s tags. |
| Deny a pairing request | `DELETE /admin/pairings/{id}` |
| Delete a device and its screens and state | `DELETE /admin/devices/{id}` |
| Create an image link | `POST /admin/screens` with `{"name":"Desk","image":{"width":800,"height":480}}`. Copy `url` from the response. |
| Replace an image link | `POST /admin/screens/{id}/link` |
| Find Cast devices, or show Portal on one again | `GET /admin/screens/cast`, or `POST /admin/screens/{id}/show` |
| List key metadata | `GET /admin/keys` |
| List stores | `GET /admin/stores` |
| Rename or delete a store | `PATCH /admin/stores/{id}` with `{"name":"Groceries"}`, or `DELETE /admin/stores/{id}`. Deleting removes its data. |
| Issue a key | `POST /admin/keys` with `{"name":"Cooking agent","devices":["<device-id>"],"expires_at":null}`. Copy `key` from the response. |
| Edit a key | `PATCH /admin/keys/{id}` with any of `name`, `devices`, `stores` (a [store access](#store-access) value) or `expires_at` (a future timestamp with timezone or null). |
| Revoke a key | `DELETE /admin/keys/{id}` |

The device starts with `POST /pairings` and an empty JSON object, then polls `GET /pairings/{id}` with the same cookie. The displayed digits help identify the browser. Only Admin can approve it.

### Storage and proxy

Portal stores screens, state set by agents and history under `PORTAL_DATA/history`. The history limit applies separately to each device and the broadcast library. Use `--no-persist` to keep these in memory until the server stops. Pairings and scoped key records still persist under `PORTAL_DATA/access`. Keep this directory private.

[Shared stores](#shared-stores) use SQLite in `PORTAL_DATA/app.db` by default. To use Postgres instead, install `oportal[postgres]` and set `PORTAL_DATABASE_URL`, `PORTAL_DATABASE_URL_FILE` or `database_url` in TOML. The Docker image includes the driver.

```sh
PORTAL_DATABASE_URL=postgresql://portal:password@localhost/portal uvx 'oportal[postgres]@latest'
```

Only stores move to Postgres. Screens, pairings, keys and uploads stay in `PORTAL_DATA`, so back up both. Run one Portal server per database. Portal creates and updates its own tables when it starts. Switching databases does not copy existing documents. If Postgres becomes unavailable, store requests return `503` and screens keep running. `--no-persist` keeps stores in memory and cannot be combined with Postgres.

If CORS blocks a public HTTPS feed, use `fetch('/proxy?url=' + encodeURIComponent(url))`. Restrict hosts with a comma-separated list or disable the proxy with `PORTAL_PROXY_ALLOWED_HOSTS=''`. With approval enabled, use literal quoted `/files/…` or `/proxy?…` paths so Portal can attach temporary access links to running sandboxed pages. Scoped agents cannot issue proxy links. Restrict proxy hosts carefully if you use `PORTAL_PROXY_HEADERS`. Protect access logs that contain temporary URLs.

```sh
PORTAL_DATA=data/
PORTAL_PERSIST=1
PORTAL_HISTORY_LIMIT=50
PORTAL_PROXY_ALLOWED_HOSTS='*'
MAX_STORE_MIB=10
MAX_HTML_MB=2
MAX_PROXY_MB=2
MAX_UPLOAD_MIB=500
MAX_MCP_FILE_MIB=2
ALLOWED_EXTENSIONS=mp4,png,jpg,jpeg,gif,webp,mp3,m4a,wav,ogg,flac,aac
```
