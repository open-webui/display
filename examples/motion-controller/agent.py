"""Steer a live level with your phone and send pitch and roll to the agent."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _portal import run

if __name__ == "__main__":
    run(__file__, key="tilt", trusted=True)
