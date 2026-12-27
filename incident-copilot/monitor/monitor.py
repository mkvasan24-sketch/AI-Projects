"""Watches the shop and raises ONE alert per outage.

Run with: python -m monitor.monitor
"""

import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv

OPEN_AT = 0.20       # open an alert when 20% of payments fail...
MIN_REQUESTS = 10    # ...out of at least this many
CLOSE_BELOW = 0.05   # close it when failures drop under 5%...
HEALTHY_CHECKS = 3   # ...this many checks in a row (avoids flapping)


class Monitor:
    """Alerts live in SQLite, so restarting the monitor does not alert twice."""

    def __init__(self, path: Path):
        self.path = path
        self.healthy = 0
        with self._db() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS alerts (
                       id INTEGER PRIMARY KEY AUTOINCREMENT,
                       opened_at TEXT NOT NULL,
                       closed_at TEXT,
                       error_rate REAL NOT NULL)"""
            )

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path)
        try:
            with db:
                yield db
        finally:
            db.close()

    def open_alert_id(self) -> int | None:
        with self._db() as db:
            row = db.execute("SELECT id FROM alerts WHERE closed_at IS NULL").fetchone()
        return row[0] if row else None

    def check(self, metrics: dict) -> str | None:
        """Look at one metrics sample. Returns "opened", "closed" or None."""
        enough = metrics["requests"] >= MIN_REQUESTS
        alert_id = self.open_alert_id()
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")

        if alert_id is None:
            self.healthy = 0
            if enough and metrics["error_rate"] >= OPEN_AT:
                with self._db() as db:
                    db.execute("INSERT INTO alerts (opened_at, error_rate) VALUES (?, ?)",
                               (stamp, metrics["error_rate"]))
                return "opened"
            return None

        # No traffic is not proof of recovery, so it does not count as healthy.
        if enough and metrics["error_rate"] < CLOSE_BELOW:
            self.healthy += 1
        else:
            self.healthy = 0
        if self.healthy >= HEALTHY_CHECKS:
            with self._db() as db:
                db.execute("UPDATE alerts SET closed_at = ? WHERE id = ?", (stamp, alert_id))
            return "closed"
        return None


def main() -> None:
    load_dotenv()
    data_dir = Path(os.getenv("DATA_DIR", "data"))
    data_dir.mkdir(parents=True, exist_ok=True)
    url = os.getenv("SHOP_URL", "http://127.0.0.1:8000")
    monitor = Monitor(data_dir / "monitor.db")
    print(f"Monitoring {url}  (Ctrl+C to stop)")

    while True:
        try:
            metrics = httpx.get(f"{url}/metrics", timeout=3).raise_for_status().json()
            event = monitor.check(metrics)
            if event == "opened":
                print(f"ALERT opened: {metrics['error_rate']:.0%} of payments are failing")
            elif event == "closed":
                print("Alert closed: payments have recovered")
        except httpx.HTTPError as error:
            print(f"Cannot reach the shop: {type(error).__name__}")
        time.sleep(2)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
