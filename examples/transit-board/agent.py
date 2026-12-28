"""Show arrivals, moving trains and the city around a station."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _portal import run

if __name__ == "__main__":
    run(__file__)
