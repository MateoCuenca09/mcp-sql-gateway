"""Validate and rewrite LLM-generated SQL before it reaches the database.

Rules enforced:
* exactly one statement, and it must be a read-only SELECT (CTEs allowed);
* every referenced table must be allowed by the caller's profile;
* a row LIMIT is always applied (and capped at the profile's ``max_rows``).
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp

from .profiles import Profile

_FORBIDDEN = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.Command,
    exp.Merge,
    exp.TruncateTable,
)


class QueryRejected(ValueError):
    """The query violates a policy. The message is safe to show to the LLM."""


def guard(sql: str, profile: Profile, dialect: str = "sqlite") -> str:
    try:
        statements = [s for s in sqlglot.parse(sql, read=dialect) if s is not None]
    except sqlglot.errors.ParseError as e:
        raise QueryRejected(f"Could not parse SQL: {e.errors[0]['description']}") from None

    if len(statements) != 1:
        raise QueryRejected("Exactly one SQL statement is allowed.")
    tree = statements[0]

    if not isinstance(tree, exp.Select | exp.Union):
        raise QueryRejected("Only SELECT queries are allowed.")
    if any(tree.find_all(*_FORBIDDEN)):
        raise QueryRejected("Only read-only queries are allowed.")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    for table in tree.find_all(exp.Table):
        name = table.name.lower()
        if name in cte_names:
            continue
        if not profile.can_read(name):
            raise QueryRejected(f"Table '{table.name}' is not available for your profile.")

    limit = tree.args.get("limit")
    current = None
    if limit is not None:
        try:
            current = int(limit.expression.name)
        except (AttributeError, ValueError):
            current = None
    if current is None or current > profile.max_rows:
        tree = tree.limit(profile.max_rows, copy=False)

    return tree.sql(dialect=dialect)
