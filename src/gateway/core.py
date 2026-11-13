"""Transport-independent gateway logic (tested without an MCP client)."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .governance import AuditLog, QuotaExceeded, mask_rows
from .profiles import ProfileRegistry
from .sql_guard import QueryRejected, guard


@dataclass
class Gateway:
    registry: ProfileRegistry
    data_db: Path
    audit: AuditLog

    def _connect_readonly(self) -> sqlite3.Connection:
        # Defense in depth: even if the guard missed something, the connection is read-only.
        return sqlite3.connect(f"file:{self.data_db.as_posix()}?mode=ro", uri=True)

    def list_tables(self, user: str) -> list[str]:
        profile = self.registry.for_user(user)
        with self._connect_readonly() as conn:
            names = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type IN ('table','view') ORDER BY name"
                )
            ]
        self.audit.record(user=user, profile=profile.name, tool="list_tables", status="ok")
        return [n for n in names if profile.can_read(n)]

    def describe_table(self, user: str, table: str) -> list[dict[str, Any]]:
        profile = self.registry.for_user(user)
        if not profile.can_read(table) or not table.replace("_", "").isalnum():
            self.audit.record(
                user=user,
                profile=profile.name,
                tool="describe_table",
                status="rejected",
                detail=table,
            )
            raise QueryRejected(f"Table '{table}' is not available for your profile.")
        with self._connect_readonly() as conn:
            cols = conn.execute(f"PRAGMA table_info('{table}')").fetchall()
        self.audit.record(
            user=user, profile=profile.name, tool="describe_table", status="ok", detail=table
        )
        return [
            {"column": c[1], "type": c[2], "masked": c[1].lower() in profile.masked_columns}
            for c in cols
        ]

    def run_query(self, user: str, sql: str) -> dict[str, Any]:
        profile = self.registry.for_user(user)
        base = {"user": user, "profile": profile.name, "tool": "run_query", "sql_in": sql}
        try:
            self.audit.check_quota(user, profile)
        except QuotaExceeded as e:
            self.audit.record(**base, status="quota", detail=str(e))
            raise
        try:
            safe_sql = guard(sql, profile)
        except QueryRejected as e:
            self.audit.record(**base, status="rejected", detail=str(e))
            raise
        try:
            with self._connect_readonly() as conn:
                cur = conn.execute(safe_sql)
                columns = [d[0] for d in cur.description]
                rows = cur.fetchall()
        except sqlite3.Error as e:
            self.audit.record(**base, sql_run=safe_sql, status="error", detail=str(e))
            raise QueryRejected(f"Database error: {e}") from None

        self.audit.record(**base, sql_run=safe_sql, status="ok", rows=len(rows))
        return {
            "columns": columns,
            "rows": mask_rows(columns, rows, profile),
            "row_count": len(rows),
            "sql_executed": safe_sql,
            "quota_remaining": profile.daily_quota - self.audit.used_today(user),
        }
