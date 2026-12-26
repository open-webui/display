# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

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
