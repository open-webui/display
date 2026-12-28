"""Read the battery level of a nearby Bluetooth Low Energy device."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _portal import run

if __name__ == "__main__":
    run(__file__, key="batteryPercent", trusted=True)
