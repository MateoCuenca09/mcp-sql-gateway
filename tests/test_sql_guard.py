import pytest

from gateway.sql_guard import QueryRejected, guard

ANALYST = "ana.analyst@example.com"


@pytest.fixture
def analyst(registry):
    return registry.for_user(ANALYST)


def test_select_gets_default_limit(analyst):
    out = guard("SELECT * FROM orders", analyst)
    assert out.upper().endswith("LIMIT 200")


def test_small_limit_is_kept(analyst):
    assert guard("SELECT * FROM orders LIMIT 5", analyst).upper().endswith("LIMIT 5")


def test_large_limit_is_capped(analyst):
    assert guard("SELECT * FROM orders LIMIT 99999", analyst).upper().endswith("LIMIT 200")


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM orders",
        "UPDATE orders SET qty = 0",
        "DROP TABLE orders",
        "INSERT INTO orders VALUES (1,1,1,1,'2025-01-01')",
        "SELECT 1; DROP TABLE orders",
        "PRAGMA table_info(orders)",
        "ATTACH DATABASE 'x.db' AS x",
    ],
)
def test_writes_and_multi_statements_rejected(analyst, sql):
    with pytest.raises(QueryRejected):
        guard(sql, analyst)


def test_table_outside_profile_rejected(analyst):
    with pytest.raises(QueryRejected, match="invoices"):
        guard("SELECT * FROM invoices", analyst)


def test_forbidden_table_in_subquery_rejected(analyst):
    with pytest.raises(QueryRejected):
        guard("SELECT * FROM orders WHERE id IN (SELECT order_id FROM invoices)", analyst)


def test_cte_names_are_not_tables(analyst):
    sql = "WITH t AS (SELECT customer_id FROM orders) SELECT COUNT(*) FROM t"
    assert "LIMIT" in guard(sql, analyst).upper()


def test_garbage_rejected(analyst):
    with pytest.raises(QueryRejected):
        guard("SELEC * FRM", analyst)
