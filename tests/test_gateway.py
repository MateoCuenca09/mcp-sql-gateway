import pytest

from gateway.governance import QuotaExceeded
from gateway.profiles import UnknownUserError
from gateway.sql_guard import QueryRejected

ANALYST = "ana.analyst@example.com"
FINANCE = "fede.finance@example.com"
MARKETING = "mia.marketing@example.com"


def test_list_tables_filtered_by_profile(gateway):
    assert gateway.list_tables(MARKETING) == ["orders", "products"]
    assert "invoices" in gateway.list_tables(FINANCE)


def test_unknown_user_denied(gateway):
    with pytest.raises(UnknownUserError):
        gateway.run_query("intruder@example.com", "SELECT 1")


def test_masking_applies_to_analyst_only(gateway):
    sql = "SELECT email FROM customers WHERE id = 1"
    masked = gateway.run_query(ANALYST, sql)["rows"][0][0]
    clear = gateway.run_query(FINANCE, sql)["rows"][0][0]
    assert masked.startswith("***") and "@" not in masked
    assert clear == "customer1@example.com"


def test_describe_marks_masked_columns(gateway):
    cols = {c["column"]: c["masked"] for c in gateway.describe_table(ANALYST, "customers")}
    assert cols["email"] is True and cols["city"] is False


def test_describe_forbidden_table(gateway):
    with pytest.raises(QueryRejected):
        gateway.describe_table(ANALYST, "invoices")


def test_every_attempt_is_audited(gateway):
    gateway.run_query(ANALYST, "SELECT COUNT(*) FROM orders")
    with pytest.raises(QueryRejected):
        gateway.run_query(ANALYST, "DELETE FROM orders")
    log = gateway.audit.recent(ANALYST)
    assert [e["status"] for e in log] == ["rejected", "ok"]
    assert log[1]["sql_run"].upper().endswith("LIMIT 200")


def test_quota_enforced(gateway):
    quota = gateway.registry.for_user(MARKETING).daily_quota
    for _ in range(quota):
        gateway.run_query(MARKETING, "SELECT 1 FROM products")
    with pytest.raises(QuotaExceeded):
        gateway.run_query(MARKETING, "SELECT 1 FROM products")
    assert gateway.audit.recent(MARKETING, 1)[0]["status"] == "quota"


def test_connection_is_read_only(gateway):
    import sqlite3

    with gateway._connect_readonly() as conn, pytest.raises(sqlite3.OperationalError):
        conn.execute("DELETE FROM orders")
