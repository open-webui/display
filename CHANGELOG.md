# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.8.1] - 2027-01-01

### Changed

- The pairing screen now links directly to **Portal Admin → Devices** in a new tab so the approval code stays visible.

## [0.8.0] - 2026-12-30

### Added

- Tags reach several devices at once. In Admin, choose **⋯ → Edit** on a device to add them. Agents send `tag` instead of `device` to show a screen, change state or list devices.

### Changed

- **Rename** is now **Edit** for devices in Admin.

## [0.7.0] - 2026-12-30

### Added

- Device keys connect buttons, sensors, lights and scripts that have no screen. In Admin, choose **Add device → No screen**. A key can only read and change its own device’s state.
- **⋯ → Add key** on a device with a screen, so a button beside a tablet can share its state.
- Admin shows the live state of devices without a screen, and when they last checked in.

### Changed

- Viewers are now called devices, in Admin and in the API. Use `device` in requests, `/admin/devices` for management and `portal.device` in HTML. Requests, webhook filters, scripts and saved screens that use `viewer` keep working.
- `GET /portal` returns `devices`, with `viewers` kept as a copy over HTTP. MCP returns only `devices`. State change events include both names.
- `/admin/devices` and `/admin/keys` return `devices` instead of `viewers` for each key’s assignments.

## [0.6.0] - 2026-12-30

### Added

- **Add screen** in Admin, with a QR code for devices that have a browser.
- Image links show a Portal screen on devices without a browser, such as ESP32 and e-ink displays. Portal draws the screen on the server. Touch and buttons are optional.
- Show Portal on Chromecast, Google TV and other Google Cast displays from Admin, with nothing to install on them.
- `:chromium` Docker image with Chromium included. `:latest` stays the same size.

## [0.5.3] - 2026-12-30

### Added

- **Show on all viewers** in Admin copies a viewer’s screen to Broadcast and shows it everywhere, after you confirm. You can also save it to Broadcast without showing it.
- Drag a saved screen onto any other viewer or **Broadcast** in Admin to copy it there. State and stores are not copied.

## [0.5.2] - 2026-12-28

### Added

- Refresh button for an open store in Admin.

### Fixed

- Every screen preview in Admin shows live state, attached stores and `/proxy` feeds, and updates in place. Before, only the screen on display received state and no preview could read stores. Previews never change data.
- **Show** in Admin keeps the viewer’s current stores attached instead of disconnecting them.

## [0.5.1] - 2026-12-28

### Changed

- Stores hold up to 10 MiB by default, up from 1 MiB. MCP accepts requests of the same size. Set `MAX_STORE_MIB` to change the limit.

### Fixed

- Pairing requests disappear from Admin about 20 seconds after the waiting browser closes, instead of staying for up to five minutes.

## [0.5.0] - 2026-12-28

### Added

- Shared stores keep a JSON object that agents and screens edit together, over HTTP, MCP or `portal.stores`. Updates merge like `portal.state`, appear live on attached screens and survive restarts. Agents create stores with `create_store`, or you can in Admin.
- Browse a store live in Admin. Add, edit and delete items, with a warning when someone else changes the item you’re editing.
- Edit screen HTML and store items in Admin with syntax highlighting, line numbers, search and autocomplete.
- Stores use SQLite by default. Set `PORTAL_DATABASE_URL` and install `oportal[postgres]` to use Postgres.
- Give each API key access to no stores, all stores or only the ones you choose. Keys that can write to all stores can also create them. A key can have store access without any viewers.

### Changed

- **Breaking:** Agents and screens now share one `portal.state`. Agent updates merge, so send only the fields to change and use null to remove one. `portal.updateState()` works as before.
- Agent updates to state do not send `statechange` events or webhooks, so agents don’t wake themselves.

### Removed

- **Breaking:** `set_portal_data`, `POST /portal/data`, `portal.data` and `portal.ondata`. Use `set_portal_state`, `POST /portal/state`, `portal.state` and `portal.onstate`. Saved screens that use the old names stop updating until you edit their HTML, and calls to `set_portal_data` fail. `get_portal` returns `state` in place of `data`. Values sent before upgrading are not carried over.

## [0.4.3] - 2026-12-28

### Changed

- Deleting a paired viewer permanently removes its saved screens and data. Broadcast screens and shared uploads stay available.

### Fixed

- Admin previews and thumbnails can load feeds through `/proxy` when viewer approval is on.

## [0.4.2] - 2026-12-28

### Added

- Enter or exit fullscreen from Viewer settings while content is on screen. Install the viewer as a web app to launch fullscreen on supported devices.

### Fixed

- Restored stdio as the default for `oportal mcp` so existing clients can connect without extra flags. `oportal` and `oportal run` still serve Streamable HTTP at `/mcp`.

## [0.4.1] - 2026-12-28

### Changed

- Portal now serves MCP over Streamable HTTP at `/mcp` by default alongside the viewer and REST API. The standard Python package and Docker image include MCP. Use `--no-mcp` to disable it.
- **Stdio clients** must now launch `oportal mcp --transport stdio`. Running `oportal mcp` alone starts the HTTP server.

## [0.4.0] - 2026-12-28

### Added

- Approve and unpair browsers in Admin. Rename a viewer in Admin or on the viewer itself. Returning browsers reconnect automatically.
- Create expiring API keys for one or more viewers. HTTP, MCP and event streams respect the same assignments.
- Updated viewer settings and Admin dialogs with compact controls and light and dark themes.

### Changed

- **Viewer approval is on by default.** Approve existing browsers once after upgrading. Pairing works over HTTP. Camera and microphone access still requires HTTPS or localhost. Set `PORTAL_REQUIRE_APPROVAL=false` for open viewing on an isolated network.
- Shared file management and attaching files to new pages require admin access. Paired viewers receive temporary media links.
- Set only `PORTAL_ADMIN_API_KEY` to accept admin and scoped keys. Portal skips `portal.key` in this mode. Setting `PORTAL_API_KEY` alongside it enables agent access to every viewer.

## [0.3.2] - 2026-12-28

### Changed

- **Breaking change** — rename `PORTAL_KEY` to `PORTAL_API_KEY` and `PORTAL_KEY_FILE` to `PORTAL_API_KEY_FILE` before upgrading. The `--api-key` flag and `portal.key` file are unchanged.

### Added

- Each viewer keeps its own screen, latest data and history across reloads and restarts. You can update saved viewers while they’re offline. Omit `viewer` to broadcast to all screens.
- Choose a viewer in Admin to create, preview, edit and publish its saved screens. Use the same `viewer` parameter for history operations over HTTP and MCP.
- Set `--admin-api-key` or `PORTAL_ADMIN_API_KEY` to restrict Admin sign-in, history deletion and file replacement or deletion. Leave it unset to keep single-key access.

## [0.3.1] - 2026-12-28

### Added

- Poll viewer state changes with authenticated `GET /portal/events` or the read-only `get_portal_events` MCP tool. Filter by viewer, keys and time range, and resume with an event ID.
- Stream the same events with `Accept: text/event-stream`. Both polling and streaming signal gaps in retained history. Existing `/events` clients continue to work.

## [0.3.0] - 2026-12-27

### Added

- Target a viewer by name or persistent ID. Run independent named overlays alongside the main screen.
- Return JavaScript results through `set_portal`, publish state with `portal.updateState()` and wait for changes with `get_portal`.
- Wake agent runtimes on state changes through authenticated SSE or signed outgoing webhooks.
- Discover viewer capabilities and configure device access. Trusted mode allows native Web APIs on a dedicated origin with explicit, revocable session approval. Ordinary content remains sandboxed.
- Upload audio for playback with browser media APIs.

## [0.2.1] - 2026-12-27

### Added

- Name a viewer and independently enable its camera and microphone in local viewer settings. Both switches default to off and remember the selected devices.
- Request an image, audio recording or video with `POST /portal/media` or MCP `get_portal_media`. Select the viewer by name or connection ID from `get_portal`. A status indicator shows the active inputs. Recordings send automatically after the requested duration.

## [0.2.0] - 2026-12-27

### Changed

- Renamed Open WebUI Display to Open WebUI Portal. Install `oportal` and run `oportal`. The `odisplay` command is an alias.
- **Breaking change** — use `/portal` in place of `/display`, including data and history routes. MCP tools now use `portal` in their names. Update live HTML to use `portal.data` and `portal.ondata`.
- Rename `DISPLAY_*` settings to `PORTAL_*`, `display.key` to `portal.key` and the `odisplay` configuration directory to `oportal`. Reuse the existing data directory or Docker volume to keep saved screens and media.

## [0.1.10] - 2026-12-26

### Fixed

- Admin now receives saved screen changes over SSE without polling or reloading unchanged previews.
- Overlays stay transparent when the display and browser use different themes.

## [0.1.9] - 2026-12-26

### Added

- Send temporary HTML overlays with `overlay: true` in `POST /display` or `set_display`. Only connected viewers see them. They never enter history or replay on reconnect.

## [0.1.8] - 2026-12-26

### Added

- Sign in to `/admin` with the API key to search, preview, rename, edit and delete saved screens. Save HTML edits as a new version, then choose **Set live** when ready.
- Browse saved screens in the thumbnail strip on desktop and mobile. Collapse the desktop sidebar to give the preview more room.
- Save a version with `POST /display/history`, rename it with `PATCH /display/history/{id}` or put it live with `POST /display/history/{id}`. History now includes `title` and `live`.
- `GET /display` reports each connected viewer’s viewport size, fullscreen state and theme.
- Push JSON with `POST /display/data` or `set_display_data` without reloading the page. Read `display.data` or set `display.ondata` to receive updates.

## [0.1.7] - 2026-12-26

### Added

- Displayed HTML can fetch public HTTPS feeds through `/proxy` when CORS blocks direct requests. Agents get a usage example in `set_display`.

## [0.1.6] - 2026-12-26

### Added

- Display remembers the last screen across restarts. Timers count downtime. Use `--no-persist` or `DISPLAY_PERSIST=0` for a temporary session.
- Browse recent screens with `GET /display/history`. Read a revision with `GET /display/history/{id}`, edit it and post it back to `/display`.
- Delete one revision with `DELETE /display/history/{id}` or clear all history with `DELETE /display/history`. Both leave the live screen and uploaded files intact.

### Removed

- Server-side sequences and `loop`. Send one HTML document with optional `duration` and handle slideshows in the page.

## [0.1.5] - 2026-12-26

### Added

- Display prints its installed version when the server starts.
- The viewer requests a screen wake lock while visible, including on the standby clock. Use localhost or HTTPS.

### Changed

- The standby screen shows a small Open WebUI logo in the top-left corner.

## [0.1.4] - 2026-12-26

### Fixed

- Press Ctrl+C once to stop Display, even with viewers connected.
- Repeated pointer events at the same position no longer keep the cursor visible.

## [0.1.3] - 2026-12-26

### Changed

- The cursor hides after three seconds of inactivity and reappears when you move the mouse.
- Docker now uses Alpine by default. Use `:latest` for the viewer and REST API or `:mcp` to also serve MCP over Streamable HTTP.

## [0.1.2] - 2026-12-26

### Changed

- Open the live screen from another device at `http://<server-ip>:8000/`. Viewers can see the screen and its linked media without a key. Controlling the screen still requires the API key.

## [0.1.1] - 2026-12-26

### Added

- Start Display with `odisplay run --api-key "…"` or keep using `odisplay`. Both `run` and `mcp` accept `--config`, `--cwd` and `--isolated`.
- Read the API key from a file with `DISPLAY_KEY_FILE`.

## [0.1.0] - 2026-12-26

### Added

- Turn any screen into a visual interface for your agents. Run `uvx odisplay@latest` and open the local viewer fullscreen.
- Show HTML until replaced, set a timer, or loop a sequence. Send `{"content":null}` to clear the screen.
- Upload images and videos once and reuse them in HTML with their `/files` URLs.
- Control the same screen through the REST API or MCP over Streamable HTTP and stdio.
