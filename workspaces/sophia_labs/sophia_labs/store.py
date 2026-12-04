"""Local progress: every check a learner runs, with its receipt.

One SQLite file in the data folder. Nothing leaves the machine.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

from . import config

_LOCK = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at REAL NOT NULL,
    module TEXT NOT NULL,
    idx INTEGER NOT NULL,
    passed INTEGER,
    source_sha256 TEXT,
    verdict TEXT,
    evidence TEXT
);
CREATE INDEX IF NOT EXISTS attempts_by_exercise ON attempts(module, idx);
"""


class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else config.data_dir() / "progress.sqlite"
        with self._conn() as conn:
            conn.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def record(self, result: dict) -> dict:
        """Saves one check_exercise result and returns it with the current fail streak."""
        evidence = result.get("evidence")
        verdict = evidence.get("verdict") or evidence.get("result") if isinstance(evidence, dict) else None
        with _LOCK, self._conn() as conn:
            conn.execute(
                "INSERT INTO attempts (at, module, idx, passed, source_sha256, verdict, evidence) VALUES (?,?,?,?,?,?,?)",
                (time.time(), result["module"], int(result.get("index", 0)),
                 None if result.get("passed") is None else int(bool(result["passed"])),
                 result.get("source_sha256"), verdict, json.dumps(evidence)[:20000]))
        return {**result, "streak": self.fail_streak(result["module"], int(result.get("index", 0)))}

    def fail_streak(self, module: str, index: int) -> int:
        """Failed checks in a row on one exercise, counting back from the newest."""
        with self._conn() as conn:
            rows = conn.execute("SELECT passed FROM attempts WHERE module=? AND idx=? ORDER BY id DESC LIMIT 20",
                                (module, index)).fetchall()
        streak = 0
        for row in rows:
            if row["passed"] == 0:
                streak += 1
            else:
                break
        return streak

    def progress(self) -> dict:
        """Passed exercises per module, plus the modules fully passed."""
        from .curriculum import MODULES

        with self._conn() as conn:
            rows = conn.execute("SELECT module, idx, MAX(passed) AS ok, COUNT(*) AS tries, "
                                "MAX(CASE WHEN passed=1 THEN source_sha256 END) AS receipt "
                                "FROM attempts GROUP BY module, idx").fetchall()
        per = {}
        for r in rows:
            per.setdefault(r["module"], {})[r["idx"]] = {"passed": bool(r["ok"]), "tries": r["tries"],
                                                         "receipt": r["receipt"]}
        completed = [m for m, spec in MODULES.items()
                     if spec["exercises"] and all(per.get(m, {}).get(i, {}).get("passed")
                                                  for i in range(len(spec["exercises"])))]
        return {"exercises": per, "completed_modules": completed}

    def history(self, limit: int = 50) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute("SELECT at, module, idx, passed, source_sha256, verdict FROM attempts "
                                "ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]
