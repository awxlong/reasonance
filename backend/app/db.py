"""SQLite storage. Each song is one row holding its JSON."""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from .schemas import Song


class SongNotFound(KeyError):
    pass


class DB:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        legacy = path.with_name("mindbeat.sqlite3")  # the app was called MindBeat before
        if not path.exists() and legacy.exists():
            legacy.rename(path)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS songs ("
                " id TEXT PRIMARY KEY, created_at TEXT NOT NULL, data TEXT NOT NULL)")

    def save(self, song: Song) -> Song:
        song.updated_at = datetime.now(timezone.utc)
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO songs (id, created_at, data) VALUES (?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET data = excluded.data",
                (song.id, song.created_at.isoformat(), song.model_dump_json()))
        return song

    def get(self, song_id: str) -> Song:
        with self._lock:
            row = self._conn.execute("SELECT data FROM songs WHERE id = ?", (song_id,)).fetchone()
        if row is None:
            raise SongNotFound(song_id)
        return Song.model_validate_json(row[0])

    def list(self, limit: int = 50) -> list[Song]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT data FROM songs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [Song.model_validate_json(r[0]) for r in rows]
