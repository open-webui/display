# Portal examples

Open the [live gallery](index.html) from a local checkout to try all 26 examples. Start with [Morning Briefing](index.html#morning-briefing), [Family Dashboard](index.html#family-dashboard), [Bedside Clock](index.html#bedside-clock) or [Translate](index.html#live-translator).

The previews run in sandboxed frames without an API key. Each folder has standalone HTML, a Python launcher and a prompt for your agent.

## Run an example

1. [Start Portal](../README.md) and [pair a viewer](../GUIDE.md#viewer-pairing) named `Kitchen`. For two screens, pair a second browser named `Office`.
2. From the repository root, set `PORTAL_URL` and enter an agent API key with access to those viewers. If Portal generated a key file, you can set `PORTAL_API_KEY_FILE` to its path instead.
3. Run a launcher with Python 3.12 or later. Each uses the standard library and [one shared client](_portal.py).

```sh
export PORTAL_URL=http://localhost:8000
export PORTAL_API_KEY='your-agent-api-key'
python examples/morning-briefing/agent.py Kitchen
python examples/morning-briefing/agent.py Kitchen --update '{"weather":"19° · Sunny","headline":"Gallery opens at noon"}'
```

Each command targets a connected viewer by name or ID. A screen replaces the current page. Announcements use a temporary overlay. Try these next.

- **Receive a decision.** Run `python examples/approval-terminal/agent.py Kitchen` and tap Approve or Decline within two minutes. The command prints the result.
- **Follow events.** Run `python examples/family-dashboard/agent.py Kitchen --watch` and check a grocery item. The agent prints JSON lines using `GET /portal/events`. Press Ctrl+C to stop watching. The screen stays open.
- **Drive two screens.** Run `python examples/presentation-controller/agent.py Kitchen Office`. Change slides on Kitchen while Python relays the index to Office.
- **Use your own agent.** Send the entire `index.html` as `content` to `set_portal`. Set `viewer`, plus `wait: true` for a result, `trusted: true` for device apps, or `overlay: true` for announcements. Each guide shows the expected input or output. Replace the sample logic with your own integrations.

## Device access

[Configure Trusted mode](../GUIDE.md#trusted-mode) for examples marked **Trusted**. Keep the tab visible, opt in on the viewer and enable only the input being used. Native browser and operating system permissions still apply. For a local [source build](../GUIDE.md#from-source), start the server with two origins. Open `http://127.0.0.1:8000` for pairing and set `PORTAL_URL` to that address in the launcher terminal.

```sh
PORTAL_VIEWER_ORIGIN=http://127.0.0.1:8000 \
PORTAL_TRUSTED_ORIGIN=http://localhost:8000 \
uv run oportal --host 127.0.0.1
```

Camera detection and OCR may download third-party JavaScript, WebAssembly and models after you start capture. Review these dependencies before granting access. Speech services may process audio remotely. Use consenting participants and sample data. Never include secrets in HTML or `--data`. Saved screens can retain their input, and events and command output may contain personal information.

## Everyday

| Example | Mode | What to try |
| --- | --- | --- |
| [Morning briefing](morning-briefing/) | Screen | Put the forecast, top priority, appointments and a headline on one screen. |
| [Kitchen assistant](kitchen-assistant/) | Screen | Cook a recipe step by step, time each stage and request a camera check. |
| [Family dashboard](family-dashboard/) | Screen | Share a weekly schedule, reminders and a shopping list. |
| [Bedside clock](bedside-clock/) | Screen | Set a local alarm and hear a spoken briefing or a repeating chime. |
| [Photo frame](photo-frame/) | Screen | Rotate your own photos with captions and pause on a favorite. |
| [Doorbell](doorbell/) | Result | Announce a visitor and return an acknowledgement to the agent. |

## Vision and audio

| Example | Mode | What to try |
| --- | --- | --- |
| [Room occupancy](room-occupancy/) | Trusted | Count people locally and report stable changes. |
| [Object detector](object-detector/) | Trusted | Identify everyday objects and report their names. |
| [Gesture controls](gesture-controls/) | Trusted | Control a reading queue with hand gestures. |
| [Document scanner](document-scanner/) | Trusted | Capture a page, read its text locally and review it before sharing. |
| [QR scanner](qr-scanner/) | Trusted | Read a QR code without opening its contents. |
| [Voice assistant](voice-assistant/) | Trusted | Send a spoken or typed command and hear an agent reply. |
| [Live translator](live-translator/) | Trusted | Show English and Spanish captions side by side. |
| [Sound monitor](sound-monitor/) | Trusted | Detect loud peaks in a selected frequency band. |

## Interactive

| Example | Mode | What to try |
| --- | --- | --- |
| [Approval terminal](approval-terminal/) | Result | Ask for an explicit yes or no and return the decision to the waiting agent. |
| [Interactive forms](interactive-forms/) | Result | Collect a meal preference, headcount and optional note in a single response. |
| [Whiteboard](whiteboard/) | Result | Draw with a pointer or stylus and send editable lines to the agent. |
| [Quiz tutor](quiz-tutor/) | Result | Answer a question and get a harder challenge or a hint based on the answer. |
| [Presentation controller](presentation-controller/) | Screen | Drive a presentation on several viewers from one controller. |
| [Shopping kiosk](shopping-kiosk/) | Result | Build a small order, calculate its total and send the basket to an agent. |

## Devices and spaces

| Example | Mode | What to try |
| --- | --- | --- |
| [Bluetooth sensor](bluetooth-sensor/) | Trusted | Read the battery level of a nearby Bluetooth Low Energy device. |
| [Serial monitor](serial-monitor/) | Trusted | Read newline-delimited values and send a line to a connected microcontroller. |
| [Environmental monitor](environmental-monitor/) | Screen | Plot temperature history, display humidity and report changes in the comfort band. |
| [Motion controller](motion-controller/) | Trusted | Steer a live level with your phone and send pitch and roll to the agent. |
| [Barcode inventory](barcode-inventory/) | Trusted | Scan barcodes or type product codes to count stock. |
| [Multi-room announcements](multi-room-announcements/) | Overlay | Show a spoken, 12-second announcement over the current screens. |
