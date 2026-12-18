from flask import Blueprint, render_template, request, jsonify, make_response, session
from app.database import query, execute
from app.auth import login_required
from app.audit_helper import log_admin_action
from datetime import date
import csv
import io

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


# ── Orders dashboard ──────────────────────────────────────────────────────────

@admin_bp.route("/orders")
@login_required
def orders():
    salons   = query("SELECT id, salon_name, salon_number FROM salons WHERE active = 1 ORDER BY salon_name")
    statuses = ["Submitted", "Pending GM Approval", "Approved", "Rejected", "Ordered"]
    return render_template("admin/orders.html", salons=salons, statuses=statuses)


@admin_bp.route("/api/orders")
@login_required
def get_orders():
    salon_id  = request.args.get("salon_id", "")
    status    = request.args.get("status", "")
    date_from = request.args.get("date_from", "")
    date_to   = request.args.get("date_to", "")

    sql  = """
        SELECT o.id, o.submitted_at, o.status, o.subtotal,
               o.budget_before_order, o.budget_after_order,
               o.order_creator_name, o.notes,
               s.salon_name, s.salon_number
        FROM orders o
        JOIN salons s ON s.id = o.salon_id
        WHERE o.status != 'Draft'
    """
    args = []

    if salon_id:
        sql  += " AND o.salon_id = ?"
        args += [salon_id]
    if status:
        sql  += " AND o.status = ?"
        args += [status]
    if date_from:
        sql  += " AND o.submitted_at >= ?"
        args += [date_from]
    if date_to:
        sql  += " AND o.submitted_at <= ?"
        args += [date_to + " 23:59:59"]

    sql += " ORDER BY o.submitted_at DESC"

    rows = query(sql, args)
    return jsonify([dict(r) for r in rows])


@admin_bp.route("/orders/<int:order_id>")
@login_required
def order_detail(order_id):
    order = query(
        """
        SELECT o.*, s.salon_name, s.salon_number, s.salon_address, s.budget_amount
        FROM orders o
        JOIN salons s ON s.id = o.salon_id
        WHERE o.id = ?
        """,
        (order_id,),
        one=True,
    )
    if not order:
        return "Order not found", 404

    items = query(
        "SELECT * FROM order_items WHERE order_id = ? ORDER BY id",
        (order_id,),
    )
    return render_template("admin/order_detail.html", order=order, items=items)


@admin_bp.route("/orders/<int:order_id>/download")
@login_required
def download_csv(order_id):
    order = query(
        """
        SELECT o.*, s.salon_name, s.salon_number, s.salon_address, s.budget_amount
        FROM orders o
        JOIN salons s ON s.id = o.salon_id
        WHERE o.id = ?
        """,
        (order_id,),
        one=True,
    )
    if not order:
        return "Order not found", 404

    items = query("SELECT * FROM order_items WHERE order_id = ? ORDER BY id", (order_id,))

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["Salon Number:", order["salon_number"]])
    writer.writerow(["Salon Address:", order["salon_address"]])
    writer.writerow([])
    writer.writerow(["Unit Type", "Category", "Product Name", "Product ID", "Quantity", "Unit Cost", "Line Total"])

    total = 0.0
    for item in items:
        line = item["unit_cost_snapshot"] * item["quantity"]
        total += line
        writer.writerow([
            item["unit_type_snapshot"],
            item["category_snapshot"],
            item["product_name_snapshot"],
            item["product_id"],
            item["quantity"],
            f"{item['unit_cost_snapshot']:.2f}",
            f"{line:.2f}",
        ])

    writer.writerow([])
    writer.writerow(["", "", "", "", "", "Total:", f"${total:.2f}"])

    filename = f"order_{order_id}_{order['salon_name'].replace(' ', '_')}.csv"
    response = make_response(output.getvalue())
    response.headers["Content-Type"]        = "text/csv"
    response.headers["Content-Disposition"] = f"attachment; filename={filename}"
    return response


@admin_bp.route("/orders/<int:order_id>/status", methods=["POST"])
@login_required
def update_status(order_id):
    data       = request.get_json()
    new_status = data.get("status", "")
    allowed    = ["Approved", "Rejected", "Ordered", "Pending GM Approval", "Submitted"]

    if new_status not in allowed:
        return jsonify({"error": "Invalid status"}), 400

    execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id))

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="update_order_status",
        details=f"Order #{order_id} -> {new_status}",
    )

    return jsonify({"message": "Status updated", "status": new_status})


# ── Settings ──────────────────────────────────────────────────────────────────

@admin_bp.route("/settings")
@login_required
def settings():
    salons       = query("SELECT id, salon_number, salon_name, budget_amount FROM salons ORDER BY salon_name")
    supply_items = query("SELECT id, name, category, vendor, active FROM supply_products ORDER BY category, name")
    categories   = query("SELECT DISTINCT category FROM products WHERE active = 1 ORDER BY category")
    unit_types   = query("SELECT DISTINCT unit_type FROM products WHERE active = 1 ORDER BY unit_type")
    price_flags  = query("SELECT * FROM price_review WHERE resolved = 0 ORDER BY flagged_at DESC")
    return render_template(
        "admin/settings.html",
        salons=salons,
        supply_items=supply_items,
        categories=categories,
        unit_types=unit_types,
        price_flags=price_flags,
    )


@admin_bp.route("/api/salons/<int:salon_id>/budget", methods=["POST"])
@login_required
def update_salon_budget(salon_id):
    data = request.get_json()
    new_budget = data.get("budget_amount")

    try:
        new_budget = float(new_budget)
        if new_budget < 0:
            return jsonify({"error": "Budget cannot be negative."}), 400
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid budget amount."}), 400

    old_salon = query("SELECT budget_amount, salon_name FROM salons WHERE id = ?", (salon_id,), one=True)
    old_budget = old_salon["budget_amount"] if old_salon else None

    execute("UPDATE salons SET budget_amount = ? WHERE id = ?", (new_budget, salon_id))

    today = date.today().isoformat()
    current_budget = query(
        """
        SELECT id, used_amount FROM salon_budgets
        WHERE salon_id = ? AND period_start <= ? AND period_end >= ?
        """,
        (salon_id, today, today),
        one=True,
    )
    if current_budget:
        new_remaining = new_budget - (current_budget["used_amount"] or 0)
        execute(
            "UPDATE salon_budgets SET budget_amount = ?, remaining_amount = ? WHERE id = ?",
            (new_budget, new_remaining, current_budget["id"]),
        )

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="update_salon_budget",
        details=f"{old_salon['salon_name'] if old_salon else salon_id}: ${old_budget} -> ${new_budget}",
    )

    return jsonify({"message": "Budget updated", "budget_amount": new_budget})


# ── Product catalog management ────────────────────────────────────────────────

@admin_bp.route("/api/products/add", methods=["POST"])
@login_required
def add_product():
    data         = request.get_json()
    product_id   = str(data.get("product_id", "")).strip()
    product_name = str(data.get("product_name", "")).strip()
    category     = str(data.get("category", "")).strip()
    unit_type    = str(data.get("unit_type", "")).strip()
    cost         = data.get("cost")

    if not all([product_id, product_name, category, unit_type]):
        return jsonify({"error": "All fields are required."}), 400

    try:
        cost = float(cost)
        if cost < 0:
            return jsonify({"error": "Cost cannot be negative."}), 400
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid cost."}), 400

    execute(
        """INSERT INTO products (product_id, product_name, category, unit_type, cost, active, source_row)
           VALUES (?, ?, ?, ?, ?, 1, NULL)""",
        (product_id, product_name, category, unit_type, cost),
    )

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="add_product",
        details=f"{product_name} (ID {product_id}, ${cost:.2f})",
    )

    return jsonify({"message": "Product added."}), 201


@admin_bp.route("/api/products/<int:internal_id>/deactivate", methods=["POST"])
@login_required
def deactivate_product(internal_id):
    product = query("SELECT product_name FROM products WHERE id = ?", (internal_id,), one=True)
    if not product:
        return jsonify({"error": "Product not found."}), 404

    execute("UPDATE products SET active = 0 WHERE id = ?", (internal_id,))

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="deactivate_product",
        details=product["product_name"],
    )

    return jsonify({"message": "Product deactivated."})


# ── Supply items management ───────────────────────────────────────────────────

@admin_bp.route("/api/supply-products/add", methods=["POST"])
@login_required
def add_supply_item():
    data     = request.get_json()
    name     = str(data.get("name", "")).strip()
    category = str(data.get("category", "")).strip()
    vendor   = str(data.get("vendor", "")).strip()

    if not all([name, category, vendor]):
        return jsonify({"error": "All fields are required."}), 400

    execute(
        "INSERT INTO supply_products (name, category, vendor, active) VALUES (?, ?, ?, 1)",
        (name, category, vendor),
    )

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="add_supply_item",
        details=f"{name} ({category}, {vendor})",
    )

    return jsonify({"message": "Supply item added."}), 201


@admin_bp.route("/api/supply-products/<int:item_id>/deactivate", methods=["POST"])
@login_required
def deactivate_supply_item(item_id):
    item = query("SELECT name FROM supply_products WHERE id = ?", (item_id,), one=True)
    if not item:
        return jsonify({"error": "Item not found."}), 404

    execute("UPDATE supply_products SET active = 0 WHERE id = ?", (item_id,))

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="deactivate_supply_item",
        details=item["name"],
    )

    return jsonify({"message": "Supply item deactivated."})


@admin_bp.route("/api/supply-products/<int:item_id>/reactivate", methods=["POST"])
@login_required
def reactivate_supply_item(item_id):
    item = query("SELECT name FROM supply_products WHERE id = ?", (item_id,), one=True)
    if not item:
        return jsonify({"error": "Item not found."}), 404

    execute("UPDATE supply_products SET active = 1 WHERE id = ?", (item_id,))

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="reactivate_supply_item",
        details=item["name"],
    )

    return jsonify({"message": "Supply item reactivated."})


# ── Catalog import ────────────────────────────────────────────────────────────

@admin_bp.route("/import/products", methods=["POST"])
@login_required
def import_products():
    from app.importer import import_products as do_import
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded."}), 400

    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected."}), 400

    ext = f.filename.rsplit(".", 1)[-1].lower()
    if ext not in ("xlsx", "xls", "csv"):
        return jsonify({"error": "Please upload an Excel (.xlsx) or CSV file."}), 400

    try:
        result = do_import(f.read(), f.filename)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if "error" in result:
        return jsonify(result), 400

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="import_products",
        details=f"Added: {result['added']}, Flagged: {result['flagged']}, Skipped: {result['skipped']}",
    )
    return jsonify(result)


@admin_bp.route("/import/supply", methods=["POST"])
@login_required
def import_supply():
    from app.importer import import_supply_items as do_import
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded."}), 400

    f = request.files["file"]
    if not f.filename:
        return jsonify({"error": "No file selected."}), 400

    ext = f.filename.rsplit(".", 1)[-1].lower()
    if ext not in ("xlsx", "xls", "csv"):
        return jsonify({"error": "Please upload an Excel (.xlsx) or CSV file."}), 400

    try:
        result = do_import(f.read(), f.filename)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if "error" in result:
        return jsonify(result), 400

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="import_supply_items",
        details=f"Added: {result['added']}, Skipped: {result['skipped']}",
    )
    return jsonify(result)


# ── Price review ──────────────────────────────────────────────────────────────

@admin_bp.route("/api/price-review/<int:item_id>/accept", methods=["POST"])
@login_required
def accept_price_change(item_id):
    item = query("SELECT * FROM price_review WHERE id = ?", (item_id,), one=True)
    if not item:
        return jsonify({"error": "Not found."}), 404

    execute(
        "UPDATE products SET cost = ? WHERE product_id = ? AND product_name = ?",
        (item["new_cost"], item["product_id"], item["product_name"]),
    )
    execute("UPDATE price_review SET resolved = 1 WHERE id = ?", (item_id,))

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="accept_price_change",
        details=f"{item['product_name']} (ID {item['product_id']}): ${item['current_cost']} -> ${item['new_cost']}",
    )
    return jsonify({"message": "Price updated."})


@admin_bp.route("/api/price-review/<int:item_id>/dismiss", methods=["POST"])
@login_required
def dismiss_price_change(item_id):
    execute("UPDATE price_review SET resolved = 1 WHERE id = ?", (item_id,))
    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="dismiss_price_change",
        details=f"Dismissed review item #{item_id}",
    )
    return jsonify({"message": "Dismissed."})
