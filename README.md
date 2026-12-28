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

Paste this into an agent that can run terminal commands.

```text
Set up Portal for me using https://raw.githubusercontent.com/open-webui/portal/main/SETUP.md
```

Open the link your agent sends you and reply with the six-digit code. Once the world clock appears, you can [go fullscreen](GUIDE.md#fullscreen-and-installation) and [keep the screen awake](GUIDE.md#keep-the-screen-awake).

<details>
<summary><strong>Set it up yourself</strong></summary>

```sh
uvx oportal@latest --host 0.0.0.0 --admin-api-key open-sesame --api-key agent-007
```

1. Scan the terminal QR code with a phone on the same Wi-Fi, or open [Portal](http://localhost:8000) on your computer. Leave the six-digit code on screen.
2. On the computer, open [Admin](http://localhost:8000/admin) in a new tab and sign in with `open-sesame`.
3. Under **Viewers**, find the matching code, name the browser `Kitchen` and click **Approve**.

</details>

### Connect your agent

If your agent can make HTTP requests, just point it at your Portal URL and give it an [agent API key](GUIDE.md#api-keys). Try this with the local demo.

```text
Use Portal at http://localhost:8000 to show a world clock on Kitchen.
Read /openapi.json and send agent-007 in the X-API-Key header.
```

**[MCP](GUIDE.md#mcp)** is also available by default. In Open WebUI or another MCP client, choose **Streamable HTTP**, append `/mcp` to your Portal URL, and use your agent key as the bearer token.

[Portal guide](GUIDE.md) · [Examples](examples/README.md) · [API keys](GUIDE.md#api-keys) · [Browser API](GUIDE.md#browser-api) · [API reference](http://localhost:8000/docs) · [Upgrading from Display](GUIDE.md#upgrading-from-display) · [Changelog](CHANGELOG.md)

[AGPL-3.0-only](LICENSE) © 2026 Open WebUI, Inc.
