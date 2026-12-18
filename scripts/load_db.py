"""
Loads data/products.csv into the products table.
Works with both PostgreSQL (Railway) and SQLite (local).
Run from the project root:
    python scripts/load_db.py
"""

import csv
import os
import sys

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

USE_POSTGRES = bool(DATABASE_URL)
CSV_PATH = os.path.join("data", "products.csv")


def load_products():
    if not os.path.exists(CSV_PATH):
        print(f"ERROR: {CSV_PATH} not found.")
        print("Run scripts/import_catalog.py first to generate it.")
        sys.exit(1)

    if USE_POSTGRES:
        import psycopg2
        con = psycopg2.connect(DATABASE_URL)
    else:
        import sqlite3
        db_path = os.path.join("instance", "app.db")
        if not os.path.exists(db_path):
            print(f"ERROR: {db_path} not found.")
            print("Run 'python app/models.py' first to create the database.")
            sys.exit(1)
        con = sqlite3.connect(db_path)

    cur = con.cursor()
    cur.execute("DELETE FROM products")

    inserted = 0
    skipped  = 0

    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                if USE_POSTGRES:
                    cur.execute(
                        """
                        INSERT INTO products
                            (product_id, product_name, category, unit_type, cost, active, source_row)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            row["product_id"].strip(),
                            row["product_name"].strip(),
                            row["category"].strip(),
                            row["unit_type"].strip(),
                            float(row["cost"]),
                            1 if row["active"].lower() in ("true", "1") else 0,
                            int(row["source_row"]) if row["source_row"] else None,
                        ),
                    )
                else:
                    cur.execute(
                        """
                        INSERT INTO products
                            (product_id, product_name, category, unit_type, cost, active, source_row)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            row["product_id"].strip(),
                            row["product_name"].strip(),
                            row["category"].strip(),
                            row["unit_type"].strip(),
                            float(row["cost"]),
                            1 if row["active"].lower() in ("true", "1") else 0,
                            int(row["source_row"]) if row["source_row"] else None,
                        ),
                    )
                inserted += 1
            except Exception as e:
                print(f"  Skipped row {row.get('source_row', '?')}: {e}")
                skipped += 1

    con.commit()

    if USE_POSTGRES:
        cur.execute("SELECT COUNT(*) FROM products")
        total = cur.fetchone()[0]
        cur.execute("SELECT COUNT(DISTINCT category) FROM products")
        cats = cur.fetchone()[0]
    else:
        total = cur.execute("SELECT COUNT(*) FROM products").fetchone()[0]
        cats  = cur.execute("SELECT COUNT(DISTINCT category) FROM products").fetchone()[0]

    con.close()

    print(f"\nLoad complete:")
    print(f"  Inserted : {inserted}")
    print(f"  Skipped  : {skipped}")
    print(f"  DB total : {total} products across {cats} categories")


if __name__ == "__main__":
    load_products()