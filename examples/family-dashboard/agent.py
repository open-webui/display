"""Share a weekly schedule, reminders and a shopping list."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _portal import run

if __name__ == "__main__":
    run(__file__, live=True, key="pickedUp", store="shopping")
