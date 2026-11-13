"""Data profiles: what each user is allowed to see.

A profile lists the tables a user may query, the columns that must be masked,
the maximum rows returned per query and a daily query quota. Users are mapped
to profiles in a YAML file (see ``config/profiles.yaml``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Profile:
    name: str
    tables: frozenset[str]
    masked_columns: frozenset[str] = field(default_factory=frozenset)
    max_rows: int = 200
    daily_quota: int = 100

    def can_read(self, table: str) -> bool:
        return "*" in self.tables or table.lower() in self.tables


class UnknownUserError(PermissionError):
    pass


@dataclass(frozen=True)
class ProfileRegistry:
    profiles: dict[str, Profile]
    users: dict[str, str]  # user id (e.g. UPN / email) -> profile name

    @classmethod
    def from_yaml(cls, path: str | Path) -> ProfileRegistry:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        profiles = {
            name: Profile(
                name=name,
                tables=frozenset(t.lower() for t in spec.get("tables", [])),
                masked_columns=frozenset(c.lower() for c in spec.get("masked_columns", [])),
                max_rows=int(spec.get("max_rows", 200)),
                daily_quota=int(spec.get("daily_quota", 100)),
            )
            for name, spec in raw["profiles"].items()
        }
        users = {u.lower(): p for u, p in raw["users"].items()}
        unknown = set(users.values()) - profiles.keys()
        if unknown:
            raise ValueError(f"Users reference undefined profiles: {sorted(unknown)}")
        return cls(profiles=profiles, users=users)

    def for_user(self, user: str) -> Profile:
        try:
            return self.profiles[self.users[user.lower()]]
        except KeyError:
            raise UnknownUserError(f"User '{user}' has no data profile") from None
