"""
app/importer.py
Handles catalog and supply item imports from Excel or CSV files.
Merge logic:
  - Products: new rows added, price changes flagged for review, existing unchanged
  - Supply items: new rows added, existing skipped
"""

import csv
import io
import os
from datetime import datetime

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)
USE_POSTGRES = bool(DATABASE_URL)


def _get_con():
    if USE_POSTGRES:
        import psycopg2
        con = psycopg2.connect(DATABASE_URL)
        return con, "%s"
    else:
        import sqlite3
        con = sqlite3.connect(os.path.join("instance", "app.db"))
        con.row_factory = sqlite3.Row
        return con, "?"


def _read_file(file_bytes: bytes, filename: str) -> list[dict]:
    """
    Reads an uploaded file (Excel or CSV) and returns a list of dicts.
    Detects format by file extension.
    """
    ext = filename.rsplit(".", 1)[-1].lower()

    if ext in ("xlsx", "xls"):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(file_bytes), read_only=True)
        ws = wb.active

        rows = []
        current_category = None
        for row in ws.iter_rows(values_only=True):
            # Category header detection (same logic as import_catalog.py)
            if row[1] and row[3] == "Cost:":
                current_category = str(row[1]).strip()
                continue
            unit_type    = row[0]
            product_name = row[1]
            product_id   = row[2]
            cost         = row[3]
            if unit_type and product_name and product_id and isinstance(cost, (int, float)):
                rows.append({
                    "product_id":   str(product_id).strip(),
                    "product_name": str(product_name).strip(),
                    "category":     current_category or "Uncategorized",
                    "unit_type":    str(unit_type).strip(),
                    "cost":         float(cost),
                })
        wb.close()
        return rows

    elif ext == "csv":
        text = file_bytes.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        rows = []
        for row in reader:
            try:
                rows.append({
                    "product_id":   str(row.get("product_id", "")).strip(),
                    "product_name": str(row.get("product_name", "")).strip(),
                    "category":     str(row.get("category", "")).strip(),
                    "unit_type":    str(row.get("unit_type", "")).strip(),
                    "cost":         float(row.get("cost", 0)),
                })
            except (ValueError, KeyError):
                continue
        return rows

    else:
        raise ValueError(f"Unsupported file type: .{ext}")


def import_products(file_bytes: bytes, filename: str) -> dict:
    """
    Merge-imports products from an Excel or CSV file.
    Returns a summary dict with counts.
    """
    rows = _read_file(file_bytes, filename)
    if not rows:
        return {"error": "No products found in file."}

    con, ph = _get_con()
    cur = con.cursor()
    now = datetime.now().isoformat(sep=" ", timespec="seconds")

    # Build lookup of existing products: (product_id, product_name) -> (internal_id, cost)
    cur.execute("SELECT id, product_id, product_name, cost FROM products")
    if USE_POSTGRES:
        cols = [d[0] for d in cur.description]
        existing = {}
        for r in cur.fetchall():
            row = dict(zip(cols, r))
            existing[(row["product_id"], row["product_name"].lower())] = row
    else:
        existing = {}
        for r in cur.fetchall():
            existing[(r["product_id"], r["product_name"].lower())] = dict(r)

    added   = 0
    flagged = 0
    skipped = 0

    # Remove old unresolved price flags before adding new ones
    cur.execute(f"DELETE FROM price_review WHERE resolved = {ph}", (0,))

    for row in rows:
        key = (row["product_id"], row["product_name"].lower())

        if key not in existing:
            # New product — add it
            cur.execute(
                f"""INSERT INTO products
                    (product_id, product_name, category, unit_type, cost, active, source_row)
                    VALUES ({ph},{ph},{ph},{ph},{ph},1,NULL)""",
                (row["product_id"], row["product_name"], row["category"],
                 row["unit_type"], row["cost"]),
            )
            added += 1
        else:
            existing_cost = existing[key]["cost"]
            if abs(existing_cost - row["cost"]) > 0.001:
                # Price changed — flag for review
                cur.execute(
                    f"""INSERT INTO price_review
                        (product_id, product_name, current_cost, new_cost, flagged_at, resolved)
                        VALUES ({ph},{ph},{ph},{ph},{ph},0)""",
                    (row["product_id"], row["product_name"],
                     existing_cost, row["cost"], now),
                )
                flagged += 1
            else:
                skipped += 1

    con.commit()
    con.close()

    return {
        "added":   added,
        "flagged": flagged,
        "skipped": skipped,
        "total":   len(rows),
    }


def import_supply_items(file_bytes: bytes, filename: str) -> dict:
    """
    Merge-imports supply items from a CSV or Excel file.
    Skips items that already exist (matched by name, case-insensitive).
    Expected columns: name, category, vendor
    """
    ext = filename.rsplit(".", 1)[-1].lower()

    if ext in ("xlsx", "xls"):
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(file_bytes), read_only=True)
        ws = wb.active
        rows = []
        headers = None
        for row in ws.iter_rows(values_only=True):
            if headers is None:
                headers = [str(c).strip().lower() if c else "" for c in row]
                continue
            if not any(row):
                continue
            row_dict = dict(zip(headers, row))
            rows.append({
                "name":     str(row_dict.get("name", "")).strip(),
                "category": str(row_dict.get("category", "")).strip(),
                "vendor":   str(row_dict.get("vendor", "")).strip(),
            })
        wb.close()
    elif ext == "csv":
        text = file_bytes.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        rows = []
        for row in reader:
            rows.append({
                "name":     str(row.get("name", "")).strip(),
                "category": str(row.get("category", "")).strip(),
                "vendor":   str(row.get("vendor", "")).strip(),
            })
    else:
        raise ValueError(f"Unsupported file type: .{ext}")

    if not rows:
        return {"error": "No items found in file."}

    con, ph = _get_con()
    cur = con.cursor()

    # Build set of existing names (lowercase)
    cur.execute("SELECT name FROM supply_products")
    existing_names = set(r[0].lower() for r in cur.fetchall())

    added   = 0
    skipped = 0

    for row in rows:
        if not row["name"] or not row["category"] or not row["vendor"]:
            continue
        if row["name"].lower() in existing_names:
            skipped += 1
        else:
            cur.execute(
                f"INSERT INTO supply_products (name, category, vendor, active) VALUES ({ph},{ph},{ph},1)",
                (row["name"], row["category"], row["vendor"]),
            )
            existing_names.add(row["name"].lower())
            added += 1

    con.commit()
    con.close()

    return {"added": added, "skipped": skipped, "total": len(rows)}