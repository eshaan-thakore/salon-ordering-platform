"""
One-time migration: moves the hardcoded supply items into the supply_products table.
Run once, locally and once on Railway, after app/models.py has created the table.

    python scripts/migrate_supply_products.py

Safe to re-run — it clears and reloads supply_products each time, so if you
need to reset back to the original list, just run this again.
"""

import os

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

USE_POSTGRES = bool(DATABASE_URL)

# Sample supply catalog (fictional items and vendors)
SUPPLY_ITEMS = [
    ("Hand soap refill", "General Supplies", "Warehouse Club"),
    ("Copy paper", "General Supplies", "Warehouse Club"),
    ("Paper towels", "General Supplies", "Warehouse Club"),
    ("Trash bags 33 gal", "General Supplies", "Warehouse Club"),
    ("Lollipops (client treats)", "General Supplies", "Warehouse Club"),
    ("Envelopes", "Office", "Office Store"),
    ("Receipt paper rolls", "Office", "Office Store"),
    ("Printer toner", "Office", "Office Store"),
    ("Pens", "Office", "Office Store"),
    ("Glass cleaner", "Cleaning", "Warehouse Club"),
    ("Disinfectant wipes", "Cleaning", "Warehouse Club"),
    ("Floor cleaner", "Cleaning", "Warehouse Club"),
    ("Broom and dustpan", "Cleaning", "Online"),
    ("Light bulbs", "Maintenance", "Online"),
    ("AA batteries", "Maintenance", "Online"),
    ("First aid kit refill", "Safety", "Online"),
]


def migrate():
    if USE_POSTGRES:
        import psycopg2
        con = psycopg2.connect(DATABASE_URL)
        cur = con.cursor()
        cur.execute("DELETE FROM supply_products")
        for name, category, vendor in SUPPLY_ITEMS:
            cur.execute(
                "INSERT INTO supply_products (name, category, vendor, active) VALUES (%s, %s, %s, 1)",
                (name, category, vendor),
            )
        con.commit()
        cur.execute("SELECT COUNT(*) FROM supply_products")
        total = cur.fetchone()[0]
        con.close()
    else:
        import sqlite3
        con = sqlite3.connect(os.path.join("instance", "app.db"))
        con.execute("DELETE FROM supply_products")
        for name, category, vendor in SUPPLY_ITEMS:
            con.execute(
                "INSERT INTO supply_products (name, category, vendor, active) VALUES (?, ?, ?, 1)",
                (name, category, vendor),
            )
        con.commit()
        total = con.execute("SELECT COUNT(*) FROM supply_products").fetchone()[0]
        con.close()

    print(f"Migrated {total} supply items into supply_products table.")


if __name__ == "__main__":
    migrate()