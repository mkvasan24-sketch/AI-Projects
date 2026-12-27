"""Deployment history, stored in SQLite.

A "deployment" is a version of the shop plus its settings. Rolling back marks the
newest version as rolled back, so the one before it becomes active again. That way
a second rollback can never bring a bad version back.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

GOOD_CONFIG = {
    "PROVIDER_URL": "https://api.payprovider.example",
    "PROVIDER_KEY_ID": "key-7f3a",
    "DB_POOL_SIZE": 10,
}

# hidden_bug stands for a mistake inside the code. It is never returned by the API,
# otherwise an investigating agent could simply read the answer.
PRIVATE_FIELDS = {"hidden_bug"}


class RollbackError(Exception):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DeploymentStore:
    def __init__(self, path: Path):
        self.path = path
        with self._db() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS deployments (
                       id INTEGER PRIMARY KEY AUTOINCREMENT,
                       version TEXT NOT NULL,
                       description TEXT NOT NULL,
                       config TEXT NOT NULL,
                       hidden_bug TEXT,
                       deployed_at TEXT NOT NULL,
                       rolled_back_at TEXT)"""
            )
            if db.execute("SELECT COUNT(*) FROM deployments").fetchone()[0] == 0:
                self._insert(db, "Initial release", GOOD_CONFIG, None)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:  # commits, or rolls back on error
                yield db
        finally:
            db.close()  # Windows cannot delete a database that is still open

    def _insert(self, db, description, config, hidden_bug):
        count = db.execute("SELECT COUNT(*) FROM deployments").fetchone()[0]
        db.execute(
            "INSERT INTO deployments (version, description, config, hidden_bug, deployed_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (f"v1.{count}", description, json.dumps(config), hidden_bug, now()),
        )

    def deploy(self, description: str, config_changes: dict | None = None,
               hidden_bug: str | None = None) -> dict:
        current = self.current()
        config = {**current["config"], **(config_changes or {})}
        with self._db() as db:
            self._insert(db, description, config, hidden_bug or current["hidden_bug"])
        return self.current()

    def current(self) -> dict:
        with self._db() as db:
            row = db.execute(
                "SELECT * FROM deployments WHERE rolled_back_at IS NULL ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._to_dict(row)

    def history(self) -> list[dict]:
        """Public history, newest first, without the hidden fields."""
        with self._db() as db:
            rows = db.execute("SELECT * FROM deployments ORDER BY id DESC").fetchall()
        return [public(self._to_dict(r)) for r in rows]

    def rollback(self, from_version: str) -> dict:
        """Undo `from_version`, but only if it is still the active version."""
        current = self.current()
        if current["version"] != from_version:
            raise RollbackError(
                f"Active version is {current['version']}, not {from_version}. Nothing changed."
            )
        with self._db() as db:
            older = db.execute(
                "SELECT COUNT(*) FROM deployments WHERE rolled_back_at IS NULL AND id < ?",
                (current["id"],),
            ).fetchone()[0]
            if older == 0:
                raise RollbackError("There is no earlier version to roll back to.")
            db.execute(
                "UPDATE deployments SET rolled_back_at = ? WHERE id = ?", (now(), current["id"])
            )
        return self.current()

    def reset(self) -> None:
        with self._db() as db:
            db.execute("DELETE FROM deployments")
            self._insert(db, "Initial release", GOOD_CONFIG, None)

    @staticmethod
    def _to_dict(row) -> dict:
        return {**dict(row), "config": json.loads(row["config"])}


def public(deployment: dict) -> dict:
    return {k: v for k, v in deployment.items() if k not in PRIVATE_FIELDS}
