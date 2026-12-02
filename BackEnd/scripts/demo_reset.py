"""Rebuild the public demo once a day: python scripts/demo_reset.py

Runs as the `demo-reset` service of docker-compose.prod.yml (profile "demo"). Every day at DEMO_RESET_HOUR
(default 3, in APP_TIMEZONE) it runs `python -m app.seed --reset`, which wipes the database and loads fresh
demo data, so whatever visitors changed is undone and "today's" attendance stays current.
DESTROYS ALL DATA: never run it against a real company's database.
"""

import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

APP_DIR = Path(__file__).resolve().parent.parent


def next_run(now: datetime, hour: int) -> datetime:
    run = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    return run if run > now else run + timedelta(days=1)


def main() -> None:
    tz = ZoneInfo(os.environ.get("APP_TIMEZONE", "Asia/Kolkata"))
    hour = int(os.environ.get("DEMO_RESET_HOUR", "3"))
    if not 0 <= hour <= 23:
        sys.exit("DEMO_RESET_HOUR must be 0-23")
    while True:
        now = datetime.now(tz)
        run = next_run(now, hour)
        print(f"Next demo reset at {run:%Y-%m-%d %H:%M %Z}", flush=True)
        time.sleep((run - now).total_seconds())
        code = subprocess.call([sys.executable, "-m", "app.seed", "--reset"], cwd=APP_DIR)
        print("Demo reset done" if code == 0 else f"Demo reset FAILED (exit code {code})", flush=True)


if __name__ == "__main__":
    main()
