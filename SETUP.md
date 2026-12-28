# Try Portal

Start this demo on an isolated network and leave it running. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) if needed.

```sh
uvx oportal@latest --host 0.0.0.0 --port 8000 --admin-api-key open-sesame --api-key agent-007
```

If port 8000 is taken, retry with the next available port, starting with `--port 8001`. Use the port that worked for all links and API calls.

1. Share `http://localhost:<port>` for this computer and the `Network` URL from the startup log for other devices. Ask the user to open either link and send back the six-digit code.
2. With `X-API-Key: open-sesame`, find the matching code in `GET /admin/viewers` under `pending`. Approve it with `POST /admin/viewers` and `{"id":"<pending-id>","name":"Kitchen"}`.
3. Build a full-screen HTML world clock. Show the browser’s local time and date in large type on a dark background. Below, show New York, London, and Tokyo with a sun or moon based on each city’s hour. Keep the clocks ticking with JavaScript and `Intl.DateTimeFormat`.
4. Send it to `POST /portal` with `X-API-Key: agent-007` and `{"viewer":"Kitchen","content":"<dashboard HTML>"}`.
5. Always end setup by asking the user in chat, “What would you like me to put on your screen next?”
