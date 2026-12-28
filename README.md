# Portal

**Turn any browser into a physical interface for your AI agents.**

Most rooms already have a phone, tablet, laptop, or TV that can run Portal. No dedicated hardware or native app required.

Finally, a job for that old tablet in your drawer. We have JARVIS at home.

Your agent writes HTML on the fly. Portal puts it on the screen you choose. A tap can send your answer back to the agent.

> Show my morning briefing in the kitchen.<br>
> Put live departures by the front door.<br>
> Turn this chat into a live project board on the office TV.

That artifact you made in chat? It’s 65 inches now.

[Browse examples](examples/README.md) · [Getting started](GUIDE.md)

## Try Portal

This command listens on all network interfaces. Use the demo keys only on an isolated network. Otherwise, replace both with your own [API keys](GUIDE.md#server-keys).

```sh
uvx oportal@latest --host 0.0.0.0 --admin-api-key open-sesame --api-key agent-007
```

1. Scan the terminal QR code with a phone on the same Wi-Fi, or open [Portal](http://localhost:8000) on your computer. Leave the six-digit code on screen.
2. On the computer, open [Admin](http://localhost:8000/admin) in a new tab and sign in with `open-sesame`.
3. Under **Viewers**, find the matching code, name the browser `Kitchen` and click **Approve**.

### Ask your agent

If your agent can make HTTP requests, all it needs is your Portal URL and an agent API key. **No MCP setup required.**

Try this prompt with the demo key. If your agent runs on another machine, replace `localhost` with the Portal host.

> Put a three-minute tea timer on the Kitchen screen with a big Start button I can tap. Use Portal at http://localhost:8000. The API spec is at `/openapi.json`. Send `agent-007` in the `X-API-Key` header.

For everyday use, [create a key](GUIDE.md#api-keys) limited to Kitchen and store it in your agent’s environment. Keep the admin key private.

**Prefer [MCP](GUIDE.md#mcp)?** It’s on by default. In Open WebUI or another compatible client, add `http://localhost:8000/mcp` as a Streamable HTTP server with your agent key as the bearer token.

### Try it with curl

```sh
curl http://localhost:8000/portal -H "X-API-Key: agent-007" \
  --json '{"viewer":"Kitchen","content":"<h1>Hello, Kitchen!</h1>"}'
```

The Portal tab should now show **Hello, Kitchen!** Omit `viewer` to reach every screen the key can access.

Choose **Viewer settings → Enter fullscreen** or [install Portal on Android](GUIDE.md#fullscreen-and-installation) to launch fullscreen.

## Camera and microphone

**Both are off by default and require [HTTPS or localhost](GUIDE.md#viewer-pairing).** In **Viewer settings**, enable the camera and save. Agents with access to Kitchen can now use it while the tab is visible.

```sh
curl --fail http://localhost:8000/portal/media -H "X-API-Key: agent-007" \
  --json '{"viewer":"Kitchen","type":"image"}' -o kitchen.jpg
```

[Portal guide](GUIDE.md) · [Examples](examples/README.md) · [API keys](GUIDE.md#api-keys) · [Browser API](GUIDE.md#browser-api) · [API reference](http://localhost:8000/docs) · [Upgrading from Display](GUIDE.md#upgrading-from-display) · [Changelog](CHANGELOG.md)

[AGPL-3.0-only](LICENSE) © 2026 Open WebUI, Inc.
