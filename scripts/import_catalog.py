import csv
import sys
from pathlib import Path
from openpyxl import load_workbook


EXCEL_PATH = Path("data") / "sample_supplier_catalog.xlsx"
OUTPUT_PRODUCTS = Path("data") / "products.csv"
OUTPUT_DUPES = Path("data") / "removed_dupes.csv"
OUTPUT_SUMMARY = Path("data") / "import_summary.txt"


def extract_products(excel_path: Path) -> list[dict]:
    wb = load_workbook(excel_path, read_only=True)
    ws = wb.active

    products = []
    current_category = None

    for row_idx, row in enumerate(ws.iter_rows(values_only=True), start=1):
        # Detect category header rows: col B has text, col D == 'Cost:'
        if row[1] and row[3] == "Cost:":
            current_category = str(row[1]).strip()
            continue

        # Detect product rows: col A (unit_type), col B (name), col C (id), col D (numeric cost)
        unit_type = row[0]
        product_name = row[1]
        product_id = row[2]
        cost = row[3]

        if unit_type and product_name and product_id and isinstance(cost, (int, float)):
            products.append(
                {
                    "source_row": row_idx,
                    "product_id": str(product_id).strip(),
                    "product_name": str(product_name).strip(),
                    "category": current_category or "Uncategorized",
                    "unit_type": str(unit_type).strip(),
                    "cost": float(cost),
                    "active": True,
                }
            )

    wb.close()
    return products


def remove_exact_duplicates(products: list[dict]) -> tuple[list[dict], list[dict]]:
    """
    An exact duplicate is a row where product_id + product_name + cost are
    all identical to a previously seen row.  Keep the first occurrence.
    Conflicting duplicates (same id, different name or price) are kept as-is.
    """
    seen: set[tuple] = set()
    clean: list[dict] = []
    removed: list[dict] = []

    for p in products:
        key = (p["product_id"], p["product_name"].lower(), p["cost"])
        if key in seen:
            removed.append(p)
        else:
            seen.add(key)
            clean.append(p)

    return clean, removed


def write_products_csv(products: list[dict], path: Path) -> None:
    fieldnames = [
        "product_id",
        "product_name",
        "category",
        "unit_type",
        "cost",
        "active",
        "source_row",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for p in products:
            writer.writerow({k: p[k] for k in fieldnames})


def write_dupes_csv(removed: list[dict], path: Path) -> None:
    fieldnames = [
        "source_row",
        "product_id",
        "product_name",
        "category",
        "unit_type",
        "cost",
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for p in removed:
            writer.writerow({k: p[k] for k in fieldnames})


def build_summary(
    raw_count: int,
    clean: list[dict],
    removed: list[dict],
) -> str:
    from collections import Counter

    lines = []
    lines.append("=" * 55)
    lines.append("  Maple Salon Co. — Catalog Import Summary")
    lines.append("=" * 55)
    lines.append(f"  Source file    : {EXCEL_PATH.name}")
    lines.append(f"  Raw products   : {raw_count}")
    lines.append(f"  Exact dupes    : {len(removed)} (removed)")
    lines.append(f"  Clean products : {len(clean)} (written to products.csv)")
    lines.append("")

    # Show conflicting duplicate IDs that were intentionally kept
    id_counts = Counter(p["product_id"] for p in clean)
    conflicts = {k: v for k, v in id_counts.items() if v > 1}
    if conflicts:
        lines.append(f"  Shared product IDs kept ({len(conflicts)} IDs, {sum(conflicts.values())} rows):")
        lines.append("  These are different products sharing an ID in the")
        lines.append("  supplier sheet. Managers will see both and pick one.")
        lines.append("")
        for pid in sorted(conflicts):
            matching = [p for p in clean if p["product_id"] == pid]
            lines.append(f"    ID {pid}:")
            for m in matching:
                lines.append(
                    f"      row {m['source_row']:4d} | {m['category'][:35]:35s} | ${m['cost']:7.2f} | {m['product_name']}"
                )
        lines.append("")

    # Category breakdown
    cat_counts = Counter(p["category"] for p in clean)
    lines.append(f"  Products by category ({len(cat_counts)} categories):")
    for cat, count in sorted(cat_counts.items(), key=lambda x: -x[1]):
        lines.append(f"    {count:4d}  {cat}")

    lines.append("")
    if removed:
        lines.append("  Exact duplicates removed:")
        for p in removed:
            lines.append(
                f"    row {p['source_row']:4d} | ID {p['product_id']:12s} | {p['product_name']}"
            )

    lines.append("")
    lines.append("  Output files:")
    lines.append(f"    {OUTPUT_PRODUCTS}  — import into database")
    lines.append(f"    {OUTPUT_DUPES}    — audit log of dropped rows")
    lines.append("=" * 55)

    return "\n".join(lines)


def main():
    if not EXCEL_PATH.exists():
        print(f"ERROR: Cannot find {EXCEL_PATH}")
        print("Place the Excel file in the same folder as this script and re-run.")
        sys.exit(1)

    print(f"Reading {EXCEL_PATH.name} ...")
    raw_products = extract_products(EXCEL_PATH)
    print(f"  Found {len(raw_products)} product rows")

    clean_products, removed_products = remove_exact_duplicates(raw_products)
    print(f"  Removed {len(removed_products)} exact duplicate(s)")
    print(f"  Clean catalog: {len(clean_products)} products")

    write_products_csv(clean_products, OUTPUT_PRODUCTS)
    write_dupes_csv(removed_products, OUTPUT_DUPES)

    summary = build_summary(len(raw_products), clean_products, removed_products)
    OUTPUT_SUMMARY.write_text(summary, encoding="utf-8")

    print(f"\n{summary}")
    print(f"\nDone. Files written to:")
    print(f"  {OUTPUT_PRODUCTS}")
    print(f"  {OUTPUT_DUPES}")
    print(f"  {OUTPUT_SUMMARY}")


if __name__ == "__main__":
    main()
