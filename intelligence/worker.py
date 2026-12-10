"""KurdWay scheduled intelligence worker."""

import fcntl
import json
import os
import time
import subprocess
import sys

from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
DATA = Path.home() / "KURDWAY" / "intelligence"

INTERVAL = 900

DATA.mkdir(parents=True, exist_ok=True)

lock = open(DATA / "worker.lock", "a")

try:
    fcntl.flock(
        lock,
        fcntl.LOCK_EX | fcntl.LOCK_NB
    )
except BlockingIOError:
    print("Worker already running")
    raise SystemExit(0)


def heartbeat(status):
    data = {
        "status": status,
        "pid": os.getpid(),
        "updated_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "interval_seconds": INTERVAL
    }

    target = DATA / "heartbeat.json"
    temporary = DATA / "heartbeat.tmp"

    temporary.write_text(json.dumps(data))
    temporary.replace(target)


while True:

    heartbeat("scanning")

    try:
        result = subprocess.run(
            [sys.executable, str(ROOT / "engine.py")],
            timeout=300,
            check=False
        )

        heartbeat(
            "idle" if result.returncode == 0
            else "scan_failed"
        )

    except Exception as exc:
        print(
            "SCAN FAILURE:",
            type(exc).__name__,
            flush=True
        )

        heartbeat("scan_failed")

    time.sleep(INTERVAL)
