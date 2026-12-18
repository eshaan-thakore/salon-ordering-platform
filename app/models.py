"""
Run once to create all tables:
    python app/models.py
"""

import os
import sqlite3

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

USE_POSTGRES = bool(DATABASE_URL)

if USE_POSTGRES:
    PK = "SERIAL PRIMARY KEY"
else:
    PK = "INTEGER PRIMARY KEY AUTOINCREMENT"

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS products (
    id           {PK},
    product_id   TEXT    NOT NULL,
    product_name TEXT    NOT NULL,
    category     TEXT    NOT NULL,
    unit_type    TEXT    NOT NULL,
    cost         REAL    NOT NULL,
    active       INTEGER NOT NULL DEFAULT 1,
    source_row   INTEGER
);

CREATE TABLE IF NOT EXISTS salons (
    id             {PK},
    salon_number   TEXT    NOT NULL UNIQUE,
    salon_name     TEXT    NOT NULL,
    salon_address  TEXT,
    manager_name   TEXT,
    manager_email  TEXT,
    budget_amount  REAL    NOT NULL DEFAULT 0,
    budget_period  TEXT    NOT NULL DEFAULT 'Monthly',
    active         INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS salon_budgets (
    id               {PK},
    salon_id         INTEGER NOT NULL,
    period_start     TEXT    NOT NULL,
    period_end       TEXT    NOT NULL,
    budget_amount    REAL    NOT NULL,
    used_amount      REAL    NOT NULL DEFAULT 0,
    remaining_amount REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id                  {PK},
    salon_id            INTEGER NOT NULL,
    order_creator_name  TEXT    NOT NULL,
    order_creator_email TEXT    NOT NULL,
    submitted_at        TEXT,
    status              TEXT    NOT NULL DEFAULT 'Draft',
    subtotal            REAL    NOT NULL DEFAULT 0,
    budget_before_order REAL,
    budget_after_order  REAL,
    notes               TEXT
);

CREATE TABLE IF NOT EXISTS order_items (
    id                    {PK},
    order_id              INTEGER NOT NULL,
    product_internal_id   INTEGER NOT NULL,
    product_id            TEXT    NOT NULL,
    product_name_snapshot TEXT    NOT NULL,
    category_snapshot     TEXT    NOT NULL,
    unit_type_snapshot    TEXT    NOT NULL,
    unit_cost_snapshot    REAL    NOT NULL,
    quantity              INTEGER NOT NULL,
    line_total            REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS supply_orders (
    id            {PK},
    order_ref     TEXT    NOT NULL UNIQUE,
    store_id      TEXT    NOT NULL,
    store_name    TEXT    NOT NULL,
    store_address TEXT    NOT NULL,
    submitted_at  TEXT    NOT NULL,
    item_count    INTEGER NOT NULL,
    email_sent    INTEGER NOT NULL DEFAULT 0,
    status        TEXT    NOT NULL DEFAULT 'Submitted',
    submitted_by  TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS supply_order_items (
    id          {PK},
    order_ref   TEXT    NOT NULL,
    item_name   TEXT    NOT NULL,
    category    TEXT    NOT NULL,
    vendor      TEXT    NOT NULL,
    quantity    INTEGER NOT NULL,
    custom_item INTEGER NOT NULL DEFAULT 0,
    notes       TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS supply_products (
    id          {PK},
    name        TEXT    NOT NULL,
    category    TEXT    NOT NULL,
    vendor      TEXT    NOT NULL,
    active      INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS price_review (
    id              {PK},
    product_id      TEXT    NOT NULL,
    product_name    TEXT    NOT NULL,
    current_cost    REAL    NOT NULL,
    new_cost        REAL    NOT NULL,
    flagged_at      TEXT    NOT NULL,
    resolved        INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          {PK},
    admin_user  TEXT    NOT NULL,
    action      TEXT    NOT NULL,
    details     TEXT,
    created_at  TEXT    NOT NULL
);
"""


def init_db():
    if USE_POSTGRES:
        import psycopg2
        con = psycopg2.connect(DATABASE_URL)
        cur = con.cursor()
        for statement in [s.strip() for s in SCHEMA.split(";") if s.strip()]:
            cur.execute(statement)
        con.commit()
        con.close()
        print("PostgreSQL database initialised.")
    else:
        os.makedirs("instance", exist_ok=True)
        con = sqlite3.connect(os.path.join("instance", "app.db"))
        con.executescript(SCHEMA)
        con.commit()
        con.close()
        print("SQLite database initialised at instance/app.db")


if __name__ == "__main__":
    init_db()