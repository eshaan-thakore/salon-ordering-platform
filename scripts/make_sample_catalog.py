"""Generate a fictional supplier order form in the same layout as a real one.

The real supplier sheet is not public. This file recreates its structure,
including the messy parts the importer has to handle:
  - category header rows (name in column B, "Cost:" in column D)
  - EACH / PACK unit types
  - exact duplicate rows (removed by the importer)
  - two different products sharing one product ID (kept, flagged in the summary)
  - supplier minimums written into product names
All brands, IDs and prices are made up.

Run from the project root:
    python scripts/make_sample_catalog.py
"""
import random
from pathlib import Path
from openpyxl import Workbook

random.seed(42)
OUT = Path("data") / "sample_supplier_catalog.xlsx"

CATALOG = {
    "House Brand Hair Care": [
        ("Daily Moisture Shampoo {s}", ["2oz", "10oz", "32oz"]),
        ("Daily Moisture Conditioner {s}", ["2oz", "10oz", "32oz"]),
        ("Clarifying Shampoo {s}", ["10oz", "32oz"]),
        ("Tea Tree Shampoo {s}", ["12oz", "32oz"]),
        ("Color Care Shampoo {s}", ["10oz"]),
        ("Leave-In Spray {s}", ["5oz", "10oz"]),
    ],
    "Men's Styling": [
        ("Matte Clay {s}", ["2oz", "3oz"]),
        ("Shine Pomade {s}", ["3oz"]),
        ("Texture Fiber {s}", ["3oz"]),
        ("Firm Hold Gel {s}", ["8oz", "33oz"]),
        ("Beard Oil {s}", ["1oz"]),
    ],
    "Styling and Finishing": [
        ("Dry Shampoo {s}", ["2oz", "6oz"]),
        ("Flexible Hairspray {s}", ["10oz"]),
        ("Smoothing Serum {s}", ["3oz", "5oz"]),
        ("Volume Mousse {s}", ["8oz"]),
        ("Heat Protect Spray {s}", ["6oz"]),
    ],
    "Salon Supplies": [
        ("Neck Strips - 24pk", None),
        ("White Towels - 12pk", None),
        ("Vinyl Gloves Medium - 100pk", None),
        ("Vinyl Gloves Large - 100pk", None),
        ("Foil Roll 500ft", None),
        ("Disposable Capes - 50pk", None),
        ("Spray Bottle 8oz", None),
        ("Sectioning Clips - 12pk", None),
    ],
    "Disinfectants and Cleaners": [
        ("Barber Disinfectant Concentrate 16oz", None),
        ("Clipper Spray 15oz", None),
        ("Disinfectant Jar", None),
        ("Surface Wipes - 160ct", None),
    ],
    "Tools and Blades": [
        ("Replacement Clipper Blade #1", None),
        ("Replacement Clipper Blade #2", None),
        ("Trimmer Blade T-Wide", None),
        ("Cutting Shear 5.5in", None),
        ("Thinning Shear 6in", None),
        ("Wide Tooth Comb", None),
        ("Styling Comb (Min 12)", None),
        ("Round Brush Medium", None),
    ],
    "Marketing and Gear": [
        ("Logo Water Bottle (Min 6)", None),
        ("Gift Card Holders - 50pk", None),
        ("Window Decal Set", None),
        ("Staff Apron - Black", None),
    ],
}


def price_for(name):
    if "pk" in name or "ct" in name:
        return round(random.uniform(6, 32), 2)
    if "Shear" in name:
        return round(random.uniform(45, 95), 2)
    if "Blade" in name:
        return round(random.uniform(18, 35), 2)
    if "32oz" in name or "33oz" in name:
        return round(random.uniform(10, 16), 2)
    if "2oz" in name or "1oz" in name:
        return round(random.uniform(2, 4), 2)
    return round(random.uniform(4.5, 14), 2)


def main():
    wb = Workbook()
    ws = wb.active
    ws.title = "Order Form"
    ws.append(["Unit", "Product", "Item #", "Cost", "Qty"])
    next_id = 3000
    rows = []
    for category, items in CATALOG.items():
        ws.append([None, category, None, "Cost:", None])
        for template, sizes in items:
            for size in (sizes or [None]):
                name = template.format(s=size) if size else template
                unit = "PACK" if ("pk" in name or "ct" in name) else "EACH"
                pid = str(next_id); next_id += 7
                row = [unit, name, pid, price_for(name), None]
                ws.append(row)
                rows.append(row)
    # Messy cases the importer must handle
    for row in rows[3:6]:
        ws.append(list(row))                                   # exact duplicates
    shared = rows[10][2]
    ws.append(["EACH", "Detangling Brush", shared, 7.25, None])  # second product, same ID
    OUT.parent.mkdir(exist_ok=True)
    wb.save(OUT)
    print(f"Wrote {OUT} with {len(rows) + 4} product rows")


if __name__ == "__main__":
    main()
