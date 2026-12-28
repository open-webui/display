# Portal

**Portal turns any browser into a physical interface for AI agents.**

Most rooms already have a phone, tablet, laptop, or TV that can run Portal. No dedicated hardware or native app required.

## Run

```sh
uvx oportal@latest
```

Open [localhost:8000](http://localhost:8000) or `http://<server-ip>:8000` on another device. Use a trusted LAN or VPN. Anyone who can reach Portal can see broadcasts and linked media.

## Show a screen

In another terminal, run this from the same directory.

```sh
export PORTAL_URL=http://localhost:8000
export PORTAL_API_KEY="$(cat portal.key)"

curl "$PORTAL_URL/portal" -H "X-API-Key: $PORTAL_API_KEY" \
  --json '{"content":"<h1>Hello, room.</h1>"}'
```

Omit `viewer` to show on all screens, or add `"viewer":"Kitchen"` to target one. [Admin](http://localhost:8000/admin) keeps each viewer’s [saved screens](GUIDE.md#saved-screens) separate.

## Camera and microphone

**Both are off by default.** On HTTPS or localhost, open **Viewer settings**, name the viewer `Kitchen`, enable the camera and save. Anyone with the API key can use enabled inputs while the tab is visible.

```sh
curl --fail "$PORTAL_URL/portal/media" -H "X-API-Key: $PORTAL_API_KEY" \
  --json '{"viewer":"Kitchen","type":"image"}' -o kitchen.jpg
```

[Portal guide](GUIDE.md) · [API keys](GUIDE.md#api-keys) · [Browser API](GUIDE.md#browser-api) · [API reference](http://localhost:8000/docs) · [Upgrading from Display](GUIDE.md#upgrading-from-display) · [Changelog](CHANGELOG.md)

[AGPL-3.0-only](LICENSE) © 2026 Open WebUI, Inc.
