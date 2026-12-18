"""
Seeds salon data into the database.
Works with both PostgreSQL (Railway) and SQLite (local).
Run from the project root:
    python scripts/seed_salons.py
"""

import os
import sys
from datetime import date
import calendar

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

USE_POSTGRES = bool(DATABASE_URL)

SALONS = [
    ("101", "Riverside Commons", "120 Riverside Dr., Springdale, AR 72762", "", "", 300.00),
    ("102", "Oak Street Center", "455 Oak St., Rogers, AR 72756", "", "", 300.00),
    ("103", "Campus Corner", "88 College Ave., Fayetteville, AR 72701", "", "", 300.00),
    ("104", "Lakeview Center", "2100 Lakeview Blvd., Bentonville, AR 72712", "", "", 300.00),
    ("105", "Hilltop Square", "710 Hilltop Rd., Joplin, MO 64801", "", "", 300.00),
]


def seed():
    if USE_POSTGRES:
        import psycopg2
        con = psycopg2.connect(DATABASE_URL)
    else:
        import sqlite3
        db_path = os.path.join("instance", "app.db")
        if not os.path.exists(db_path):
            print(f"ERROR: {db_path} not found.")
            print("Run 'python app/models.py' first.")
            sys.exit(1)
        con = sqlite3.connect(db_path)

    cur = con.cursor()

    cur.execute("DELETE FROM salon_budgets")
    cur.execute("DELETE FROM salons")

    today        = date.today()
    period_start = date(today.year, today.month, 1)
    last_day     = calendar.monthrange(today.year, today.month)[1]
    period_end   = date(today.year, today.month, last_day)

    for number, name, address, manager, email, budget in SALONS:
        if USE_POSTGRES:
            cur.execute(
                """
                INSERT INTO salons (salon_number, salon_name, salon_address, manager_name, manager_email, budget_amount, budget_period, active)
                VALUES (%s, %s, %s, %s, %s, %s, 'Monthly', 1) RETURNING id
                """,
                (number, name, address, manager, email, budget),
            )
            salon_id = cur.fetchone()[0]
            cur.execute(
                """
                INSERT INTO salon_budgets (salon_id, period_start, period_end, budget_amount, used_amount, remaining_amount)
                VALUES (%s, %s, %s, %s, 0, %s)
                """,
                (salon_id, period_start.isoformat(), period_end.isoformat(), budget, budget),
            )
        else:
            cur.execute(
                """
                INSERT INTO salons (salon_number, salon_name, salon_address, manager_name, manager_email, budget_amount, budget_period, active)
                VALUES (?, ?, ?, ?, ?, ?, 'Monthly', 1)
                """,
                (number, name, address, manager, email, budget),
            )
            salon_id = cur.lastrowid
            cur.execute(
                """
                INSERT INTO salon_budgets (salon_id, period_start, period_end, budget_amount, used_amount, remaining_amount)
                VALUES (?, ?, ?, ?, 0, ?)
                """,
                (salon_id, period_start.isoformat(), period_end.isoformat(), budget, budget),
            )

    con.commit()

    if USE_POSTGRES:
        cur.execute("SELECT salon_number, salon_name, salon_address, budget_amount FROM salons")
        rows = cur.fetchall()
    else:
        rows = cur.execute("SELECT salon_number, salon_name, salon_address, budget_amount FROM salons").fetchall()

    con.close()

    print(f"\nSeeded {len(rows)} salons:\n")
    for r in rows:
        print(f"  [{r[0]}] {r[1]:<35} {r[2]:<50} budget: ${r[3]:,.2f}")


if __name__ == "__main__":
    seed()