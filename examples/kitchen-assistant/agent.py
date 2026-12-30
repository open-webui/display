"""Cook a recipe step by step, time each stage and request a camera check."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _portal import request, run


def respond(value, targets):
    if isinstance(value, dict) and value.get("photo"):
        from tempfile import NamedTemporaryFile

        image = request("/portal/media", {"device": targets[0], "type": "image"})
        with NamedTemporaryFile(suffix=".jpg", delete=False) as photo:
            photo.write(image)
        print(f"Review {photo.name}", file=sys.stderr)
        request(
            "/portal/state", {"feedback": "Photo saved for review."}, device=targets[0]
        )


if __name__ == "__main__":
    run(__file__, live=True, key="kitchen", respond=respond)
