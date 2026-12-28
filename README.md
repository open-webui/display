## Portal

**Turn any browser into a physical interface for your AI agents.**

Most rooms already have a phone, tablet, laptop, or TV that can run Portal. No dedicated hardware or native app required. Just tell your agent what you want and where you want it.

Finally, a job for that old tablet in your drawer. We have JARVIS at home.

Open Portal on any screen, then just ask.

> Show my morning briefing in the kitchen.<br>
> Put live departures by the front door.<br>
> Turn this chat into a live project board on the office TV.

That artifact you made in chat? It’s 65 inches now.

[Browse examples](examples/README.md) · [Getting started](GUIDE.md)

### Try Portal

Run this demo only on an isolated network. For everyday use, [set your own keys](GUIDE.md#server-keys).

#### Let your agent set it up

Paste this into an agent that can run terminal commands.

```text
Set up Portal for me using https://raw.githubusercontent.com/open-webui/portal/main/SETUP.md
```

Open the link your agent sends you and reply with the six-digit code. Your screen turns into a live world clock with your local time front and center.

#### Set it up yourself

```sh
uvx oportal@latest --host 0.0.0.0 --admin-api-key open-sesame --api-key agent-007
```

1. Scan the terminal QR code with a phone on the same Wi-Fi, or open [Portal](http://localhost:8000) on your computer. Leave the six-digit code on screen.
2. On the computer, open [Admin](http://localhost:8000/admin) in a new tab and sign in with `open-sesame`.
3. Under **Viewers**, find the matching code, name the browser `Kitchen` and click **Approve**.

##### Show a world clock

Paste this prompt into any agent that can make HTTP requests. If it runs on another machine, replace `localhost` with the Portal host. **No MCP setup required.**

> Turn the Kitchen screen into a world clock. Make the local time and date big enough to read across the room. Below, show the time in New York, London, and Tokyo with a sun or moon for each city. Use Portal at http://localhost:8000. The API spec is at `/openapi.json`. Send `agent-007` in the `X-API-Key` header.

For everyday use, [create a key](GUIDE.md#api-keys) limited to Kitchen and store it in your agent’s environment. Keep the admin key private.

**Prefer [MCP](GUIDE.md#mcp)?** It’s on by default. In Open WebUI or another compatible client, add `http://localhost:8000/mcp` as a Streamable HTTP server with your agent key as the bearer token.

##### Or send a message with curl

```sh
curl http://localhost:8000/portal -H "X-API-Key: agent-007" \
  --json '{"viewer":"Kitchen","content":"<h1>Hello, Kitchen!</h1>"}'
```

The Portal tab should now show **Hello, Kitchen!** Omit `viewer` to reach every screen the key can access.

Choose **Viewer settings → Enter fullscreen** or [install Portal on Android](GUIDE.md#fullscreen-and-installation) to launch fullscreen.

**Want the screen to stay awake?** You can [change the device’s sleep settings](GUIDE.md#keep-the-screen-awake) even on the HTTP demo. On `localhost` or [HTTPS](GUIDE.md#https-on-another-device), Portal automatically asks the browser to keep the screen awake while the tab is visible.

### Camera and microphone

Both are off by default and require HTTPS or `localhost`. For HTTPS on another device, try [Tailscale Serve or a named Cloudflare Tunnel](GUIDE.md#https-on-another-device).

In **Viewer settings**, enable the camera and save. Agents with access to Kitchen can now use it while the tab is visible. Replace the demo key and viewer name below if you changed them.

```sh
curl --fail http://localhost:8000/portal/media -H "X-API-Key: agent-007" \
  --json '{"viewer":"Kitchen","type":"image"}' -o kitchen.jpg
```

[Portal guide](GUIDE.md) · [Examples](examples/README.md) · [API keys](GUIDE.md#api-keys) · [Browser API](GUIDE.md#browser-api) · [API reference](http://localhost:8000/docs) · [Upgrading from Display](GUIDE.md#upgrading-from-display) · [Changelog](CHANGELOG.md)

[AGPL-3.0-only](LICENSE) © 2026 Open WebUI, Inc.
