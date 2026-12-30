"""Send a spoken or typed command and hear an agent reply."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _portal import request, run


def respond(value, targets):
    from datetime import datetime

    text = value["text"].casefold()
    if "time" in text:
        reply = datetime.now().strftime("It’s %H:%M.")
    elif "date" in text or "day" in text:
        reply = datetime.now().strftime("Today is %A, %B %d.")
    else:
        reply = "I heard " + value["text"]
    request("/portal/state", {"reply": reply}, device=targets[0])


if __name__ == "__main__":
    run(__file__, live=True, key="voiceCommand", trusted=True, respond=respond)
