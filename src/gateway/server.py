"""MCP server entry point (stdio transport).

Identity: in this demo the caller is taken from the ``GATEWAY_USER`` environment
variable set in the MCP client config. In production you would run the server over
HTTP behind OAuth (e.g. Microsoft Entra ID) and read the user from the validated
token instead — the governance layer does not change.
"""

from __future__ import annotations

import functools
import json
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .core import Gateway
from .governance import AuditLog
from .profiles import ProfileRegistry
from .sql_guard import QueryRejected

ROOT = Path(__file__).resolve().parents[2]


def build_gateway() -> Gateway:
    return Gateway(
        registry=ProfileRegistry.from_yaml(
            os.environ.get("GATEWAY_PROFILES", ROOT / "config" / "profiles.yaml")
        ),
        data_db=Path(os.environ.get("GATEWAY_DATA_DB", ROOT / "data" / "demo.db")),
        audit=AuditLog(os.environ.get("GATEWAY_AUDIT_DB", ROOT / "data" / "audit.db")),
    )


mcp = MCPServer("sql-gateway")
_gateway: Gateway | None = None


def _gw() -> Gateway:
    global _gateway
    if _gateway is None:
        _gateway = build_gateway()
    return _gateway


def _user() -> str:
    user = os.environ.get("GATEWAY_USER")
    if not user:
        raise PermissionError("GATEWAY_USER is not set; the gateway refuses anonymous access.")
    return user


def policy_errors(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Return policy violations to the LLM as readable tool errors so it can self-correct."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except (QueryRejected, PermissionError) as e:
            raise ToolError(str(e)) from e

    return wrapper


@mcp.tool()
@policy_errors
def list_tables() -> list[str]:
    """List the tables and views you are allowed to query."""
    return _gw().list_tables(_user())


@mcp.tool()
@policy_errors
def describe_table(table: str) -> str:
    """Show the columns of a table. Masked columns return hashed values."""
    return json.dumps(_gw().describe_table(_user(), table), indent=2)


@mcp.tool()
@policy_errors
def run_query(sql: str) -> str:
    """Run a single read-only SELECT (SQLite dialect). A row limit is always applied."""
    return json.dumps(_gw().run_query(_user(), sql), default=str)


@mcp.tool()
@policy_errors
def my_recent_queries(limit: int = 10) -> str:
    """Show your own most recent entries in the audit log."""
    return json.dumps(_gw().audit.recent(_user(), limit), indent=2)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
