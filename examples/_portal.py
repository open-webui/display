"""Small standard-library HTTP client shared by the examples. Keys stay in Python."""

import argparse
import json
import os
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def request(path, body=None, **query):
    url = os.getenv("PORTAL_URL", "http://127.0.0.1:8000").rstrip("/") + path
    key = os.getenv("PORTAL_API_KEY")
    if not key and os.getenv("PORTAL_API_KEY_FILE"):
        key = Path(os.environ["PORTAL_API_KEY_FILE"]).read_text().strip()
    if not key:
        raise SystemExit("Set PORTAL_API_KEY or PORTAL_API_KEY_FILE.")
    if query:
        url += "?" + urlencode(query)
    payload = None if body is None else json.dumps(body, allow_nan=False).encode()
    headers = {"X-API-Key": key, "Content-Type": "application/json"}
    try:
        with build_opener(NoRedirect).open(
            Request(url, payload, headers), timeout=130
        ) as r:
            return (
                json.load(r)
                if r.headers.get_content_type() == "application/json"
                else r.read()
            )
    except HTTPError as exc:
        raise SystemExit(
            f"Portal returned {exc.code}: {exc.read(300).decode(errors='replace')}"
        ) from None
    except (URLError, TimeoutError) as exc:
        raise SystemExit(f"Could not reach Portal: {exc}") from None


def inputs(text):
    value = json.loads(text)
    if not isinstance(value, dict):
        raise argparse.ArgumentTypeError("Expected a JSON object.")
    return value


def run(
    script,
    *,
    key=None,
    trusted=False,
    wait=False,
    multi=False,
    overlay=None,
    respond=None,
    live=False,
    store=None,
):
    """Send the adjacent HTML to explicit devices. Follow one state key on the first device."""
    folder = Path(script).resolve().parent
    html = (folder / "index.html").read_text(encoding="utf-8")
    input_tag = '<script type="application/json" id="input">'
    parser = argparse.ArgumentParser(description=folder.name)
    parser.add_argument(
        "devices", nargs="+" if multi else 1, metavar="DEVICE", help="Device name or ID"
    )
    if input_tag in html:
        parser.add_argument(
            "--data", type=inputs, default={}, help="Initial JSON object"
        )
    if live:
        parser.add_argument(
            "--update", type=inputs, help="Only merge into portal.state on the current page"
        )
    if key:
        parser.add_argument(
            "--watch", action="store_true", help="Print new changes as JSON lines"
        )
    if store:
        parser.add_argument("--store", help=f"Shared store for {store}, by name or ID")
    args = parser.parse_args()
    watching = getattr(args, "watch", False)
    targets = []
    for name in args.devices:
        devices = request("/portal", device=name)["devices"]
        if len(devices) != 1:
            parser.error(f"Connect {name} first.")
        device = devices[0]
        if trusted and not device.get("trusted"):
            parser.error(f"Enable Trusted mode in {name} and keep it visible.")
        if device["id"] in targets:
            parser.error("Choose different devices.")
        targets.append(device["id"])
    if getattr(args, "update", None) is not None:
        for target in targets:
            request("/portal/state", args.update, device=target)
        return
    filters = {"device": targets[0], "key": key}
    if watching:
        cursor = request("/portal/events", **filters)["last_event_id"]
    screens = {}
    for target in targets:
        page = html
        if input_tag in html:
            data = dict(args.data)
            # Escape '<' so input cannot terminate the script element.
            initial = json.dumps(data, allow_nan=False).replace("<", "\\u003c")
            before, _, after = html.partition(input_tag)
            page = before + input_tag + initial + after[after.index("</script>") :]
        screens[target] = page
        body = {"device": target, "content": page, "trusted": trusted}
        if getattr(args, "store", None):
            body["stores"] = {store: {"id": args.store, "access": "write"}}
        if overlay:
            body.update(overlay=True, overlay_id=overlay, duration=12)
        if wait:
            body.update(wait=True, timeout=120)
        reply = request("/portal", body)
        print(json.dumps(reply), flush=True)
    if watching:
        print(
            f"Watching {key}. Press Ctrl+C to leave the screen running.",
            file=sys.stderr,
        )
        try:
            while True:
                page = request(
                    "/portal/events",
                    **filters,
                    **({"last_event_id": cursor} if cursor else {}),
                )
                if page["truncated"]:
                    raise SystemExit(
                        "Event history expired. Check the device and restart the example."
                    )
                cursor = page["last_event_id"]
                for event in page["events"]:
                    value = event["changes"].get(key)
                    if value is None:
                        continue
                    print(json.dumps(event), flush=True)
                    if respond:
                        for target, content in screens.items():
                            if request("/portal", device=target)["content"] != content:
                                raise SystemExit("Screen replaced. Stopped responding.")
                        respond(value, targets)
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
