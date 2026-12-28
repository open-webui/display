# Portal examples

Nine screens worth leaving on a wall. To see them all running, clone or download the repository and open `examples/index.html` in your browser. No server or API key required.

Each folder has one standalone HTML file, a Python launcher and a prompt for your agent. The visuals are WebGL models drawn from the data on screen, with no images or libraries. They need a browser with WebGL 2. The transit board also reads live public feeds.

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
- **Speak to two rooms.** Run `python examples/multi-room-announcements/agent.py Kitchen Office --data '{"message":"Dinner is ready."}'`. Both screens keep running underneath.
- **Use your own agent.** Send the entire `index.html` as `content` to `set_portal`. Set `viewer`, plus `wait: true` for a result, `trusted: true` for device apps, or `overlay: true` for announcements. Each guide shows the expected input or output. Replace the sample logic with your own integrations.

## Device access

[Configure Trusted mode](../GUIDE.md#trusted-mode) for examples marked **Trusted**. Keep the tab visible, opt in on the viewer and enable only the input being used. Native browser and operating system permissions still apply. For a local [source build](../GUIDE.md#from-source), start the server with two origins. Open `http://127.0.0.1:8000` for pairing and set `PORTAL_URL` to that address in the launcher terminal.

```sh
PORTAL_VIEWER_ORIGIN=http://127.0.0.1:8000 \
PORTAL_TRUSTED_ORIGIN=http://localhost:8000 \
uv run oportal --host 127.0.0.1
```

Speech services may process audio remotely. Use consenting participants and sample data. Never include secrets in HTML or `--data`. Saved screens can retain their input, and events and command output may contain personal information.

## Screens

| Example | Mode | What to try |
| --- | --- | --- |
| [Morning briefing](morning-briefing/) | Screen | Put the forecast, top priority, appointments and a headline under today’s sun. |
| [Transit board](transit-board/) | Screen | Follow live arrivals, moving trains and service alerts at a station. |
| [Voice assistant](voice-assistant/) | Trusted | Send a spoken or typed command and hear an agent reply. |
| [Kitchen assistant](kitchen-assistant/) | Screen | Cook a recipe step by step, time each stage and request a camera check. |
| [Bedside clock](bedside-clock/) | Screen | Set a local alarm and hear a spoken briefing or a repeating chime. |
| [Family dashboard](family-dashboard/) | Screen | Share a weekly schedule, reminders and a shopping list. |
| [Environmental monitor](environmental-monitor/) | Screen | Plot temperature history, display humidity and report changes in the comfort band. |
| [Approval terminal](approval-terminal/) | Result | Ask for an explicit yes or no and return the decision to the waiting agent. |
| [Multi-room announcements](multi-room-announcements/) | Overlay | Show a spoken, 12-second announcement over the current screens. |
