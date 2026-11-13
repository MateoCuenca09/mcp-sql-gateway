"""Create data/demo.db with a small, fully synthetic retail dataset."""

from __future__ import annotations

import random
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

FIRST = ["Ana", "Bruno", "Carla", "Diego", "Elena", "Facundo", "Gala", "Hugo", "Inés", "Juan"]
LAST = ["Pérez", "Gómez", "Díaz", "Romero", "Sosa", "Torres", "Ruiz", "Álvarez"]
PRODUCTS = [
    ("Coffee beans 1kg", "grocery", 18.5),
    ("French press", "kitchen", 32.0),
    ("Ceramic mug", "kitchen", 9.9),
    ("Electric kettle", "kitchen", 45.0),
    ("Green tea 100g", "grocery", 7.5),
    ("Grinder", "kitchen", 59.0),
]


def seed(path: Path, n_customers: int = 50, n_orders: int = 400, rng_seed: int = 42) -> None:
    rng = random.Random(rng_seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, email TEXT, phone TEXT,
                                city TEXT, created_at TEXT);
        CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price REAL);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, product_id INTEGER,
                             qty INTEGER, order_date TEXT);
        CREATE TABLE invoices (id INTEGER PRIMARY KEY, order_id INTEGER, amount REAL,
                               status TEXT, due_date TEXT);
        """
    )
    cities = ["Córdoba", "Rosario", "Mendoza", "Buenos Aires", "Salta"]
    for i in range(1, n_customers + 1):
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        conn.execute(
            "INSERT INTO customers VALUES (?,?,?,?,?,?)",
            (
                i,
                name,
                f"customer{i}@example.com",
                f"+00 555 {1000 + i}",
                rng.choice(cities),
                str(date(2024, 1, 1) + timedelta(days=rng.randint(0, 300))),
            ),
        )
    conn.executemany(
        "INSERT INTO products VALUES (?,?,?,?)",
        [(i, *p) for i, p in enumerate(PRODUCTS, start=1)],
    )
    for i in range(1, n_orders + 1):
        pid = rng.randint(1, len(PRODUCTS))
        qty = rng.randint(1, 5)
        d = date(2025, 1, 1) + timedelta(days=rng.randint(0, 364))
        conn.execute(
            "INSERT INTO orders VALUES (?,?,?,?,?)",
            (i, rng.randint(1, n_customers), pid, qty, str(d)),
        )
        conn.execute(
            "INSERT INTO invoices VALUES (?,?,?,?,?)",
            (
                i,
                i,
                round(PRODUCTS[pid - 1][2] * qty, 2),
                rng.choice(["paid", "paid", "paid", "overdue", "open"]),
                str(d + timedelta(days=30)),
            ),
        )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parents[1] / "data/demo.db"
    seed(target)
    print(f"Seeded {target}")
