import importlib.util
from pathlib import Path

import pytest

from gateway.core import Gateway
from gateway.governance import AuditLog
from gateway.profiles import ProfileRegistry

ROOT = Path(__file__).resolve().parents[1]

_spec = importlib.util.spec_from_file_location("seed", ROOT / "scripts" / "seed_demo_db.py")
seed_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed_mod)


@pytest.fixture
def registry() -> ProfileRegistry:
    return ProfileRegistry.from_yaml(ROOT / "config" / "profiles.yaml")


@pytest.fixture
def gateway(tmp_path, registry) -> Gateway:
    db = tmp_path / "demo.db"
    seed_mod.seed(db)
    return Gateway(registry=registry, data_db=db, audit=AuditLog(tmp_path / "audit.db"))
