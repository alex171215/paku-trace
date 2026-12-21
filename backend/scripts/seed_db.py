"""Idempotent database seed script invoked on Docker startup (or standalone)."""

from __future__ import annotations

import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import repo  # noqa: E402


def main() -> None:
    if repo.use_postgres:
        for attempt in range(1, 15):
            try:
                count = repo.seed_demo_data()
                print(f"[seed_db] Seeded {count} SIMULATED_DEMO farms + 5 COA layers into PostGIS.")
                return
            except Exception as exc:
                print(f"[seed_db] Waiting for PostGIS (attempt {attempt}/15): {exc}")
                time.sleep(2)
        raise RuntimeError("Could not connect to PostGIS after 15 attempts.")
    count = repo.seed_demo_data()
    print(f"[seed_db] Seeded {count} SIMULATED_DEMO farms + 5 COA layers in memory.")


if __name__ == "__main__":
    main()
