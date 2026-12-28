"""Drive a presentation on several viewers from one controller."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _portal import request, run


def respond(value, targets):
    if type(value) is int:
        for audience in targets[1:]:
            request("/portal/data", {"slide": value}, viewer=audience)


if __name__ == "__main__":
    run(__file__, live=True, key="slide", multi=True, respond=respond)
