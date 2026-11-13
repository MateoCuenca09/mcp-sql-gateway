"""Masking, quotas and audit log — stored in the gateway's own SQLite file."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .profiles import Profile


def mask_value(value: Any) -> Any:
    """Replace a sensitive value with a short, stable hash (joins still work)."""
    if value is None:
        return None
    digest = hashlib.sha256(str(value).encode()).hexdigest()[:8]
    return f"***{digest}"


def mask_rows(columns: list[str], rows: list[tuple], profile: Profile) -> list[list[Any]]:
    masked_idx = {i for i, c in enumerate(columns) if c.lower() in profile.masked_columns}
    return [[mask_value(v) if i in masked_idx else v for i, v in enumerate(row)] for row in rows]


class QuotaExceeded(PermissionError):
    pass


class AuditLog:
    """Append-only log of every query attempt, plus daily quota accounting."""

    def __init__(self, path: str | Path):
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                user TEXT NOT NULL,
                profile TEXT NOT NULL,
                tool TEXT NOT NULL,
                sql_in TEXT,
                sql_run TEXT,
                status TEXT NOT NULL,     -- ok | rejected | error | quota
                rows INTEGER,
                detail TEXT
            )"""
        )
        self._conn.commit()

    @staticmethod
    def _today() -> str:
        return datetime.now(UTC).date().isoformat()

    def used_today(self, user: str) -> int:
        (n,) = self._conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE user = ? AND status = 'ok' AND ts >= ?",
            (user, self._today()),
        ).fetchone()
        return n

    def check_quota(self, user: str, profile: Profile) -> None:
        if self.used_today(user) >= profile.daily_quota:
            raise QuotaExceeded(
                f"Daily quota of {profile.daily_quota} queries reached for '{user}'."
            )

    def record(
        self,
        *,
        user: str,
        profile: str,
        tool: str,
        status: str,
        sql_in: str | None = None,
        sql_run: str | None = None,
        rows: int | None = None,
        detail: str | None = None,
    ) -> None:
        self._conn.execute(
            "INSERT INTO audit_log (ts, user, profile, tool, sql_in, sql_run, status, rows, detail)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                datetime.now(UTC).isoformat(timespec="seconds"),
                user,
                profile,
                tool,
                sql_in,
                sql_run,
                status,
                rows,
                detail,
            ),
        )
        self._conn.commit()

    def recent(self, user: str, limit: int = 20) -> list[dict[str, Any]]:
        cur = self._conn.execute(
            "SELECT ts, tool, status, rows, sql_run, detail FROM audit_log"
            " WHERE user = ? ORDER BY id DESC LIMIT ?",
            (user, limit),
        )
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]
