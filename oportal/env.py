"""Settings for storage, read once from the environment."""

import os
from pathlib import Path

DATA_DIR = Path(os.getenv("PORTAL_DATA", "data"))
DATA_DIR.mkdir(exist_ok=True, parents=True)
PERSIST = os.getenv("PORTAL_PERSIST", "1").lower() not in {"0", "false", "off", "no"}

# SQLite in the data folder by default, or in memory when persistence is off.
DATABASE_URL = os.getenv("PORTAL_DATABASE_URL")
if not DATABASE_URL:
    DATABASE_URL = f"sqlite+aiosqlite:///{DATA_DIR / 'app.db' if PERSIST else ':memory:'}"
elif not PERSIST:
    raise RuntimeError("PORTAL_DATABASE_URL cannot be used with persistence disabled")
elif not DATABASE_URL.startswith(("postgres://", "postgresql://")):
    raise RuntimeError("PORTAL_DATABASE_URL must be a postgresql:// URL")
else:
    DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.split("://", 1)[1]

MAX_STORE_MIB = int(os.getenv("MAX_STORE_MIB", "10"))
if MAX_STORE_MIB < 1:
    raise RuntimeError("MAX_STORE_MIB must be a positive integer")
