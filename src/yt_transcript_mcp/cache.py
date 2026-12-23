"""Kleiner SQLite-Cache. Journal bleibt auf DELETE, WAL verträgt keine Bind-Mounts."""

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

DAY = 86400


class Cache:
    def __init__(self, path: str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False, timeout=10)
        with self._lock, self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS entries "
                "(key TEXT PRIMARY KEY, expires REAL NOT NULL, value TEXT NOT NULL)"
            )
            self._db.execute("DELETE FROM entries WHERE expires < ?", (time.time(),))

    def get(self, key: str) -> Any | None:
        with self._lock:
            row = self._db.execute(
                "SELECT value FROM entries WHERE key = ? AND expires >= ?", (key, time.time())
            ).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, value: Any, ttl: float) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR REPLACE INTO entries VALUES (?, ?, ?)",
                (key, time.time() + ttl, json.dumps(value, ensure_ascii=False)),
            )
