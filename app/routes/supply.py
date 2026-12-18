import os
import threading
from datetime import datetime, timezone

from flask import (
    Blueprint, Response, current_app, jsonify, render_template, request, session
)

from app.database import query, execute
from app.auth import login_required
from app.audit_helper import log_admin_action
from app.email_service import build_xlsx, send_order_email

supply_bp = Blueprint("supply", __name__)

# Same status set as product orders so the dashboard can share badge styling.
SUPPLY_STATUSES = ["Submitted", "Pending GM Approval", "Approved", "Rejected", "Ordered"]


# ── Database URL helper ────────────────────────────────────────────────────────

def _get_db_url():
    url = os.environ.get("DATABASE_URL", "")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url

DATABASE_URL = _get_db_url()
USE_POSTGRES  = bool(DATABASE_URL)


def _execute(sql, args=()):
    """
    Standalone execute that works both inside and outside Flask app context.
    Always uses integers, never booleans.
    """
    args = tuple(int(a) if isinstance(a, bool) else a for a in args)

    if USE_POSTGRES:
        import psycopg2
        sql = sql.replace("?", "%s")
        con = psycopg2.connect(DATABASE_URL)
        cur = con.cursor()
        if sql.strip().upper().startswith("INSERT"):
            cur.execute(sql + " RETURNING id", args)
        else:
            cur.execute(sql, args)
        con.commit()
        result = cur.fetchone() if sql.strip().upper().startswith("INSERT") else None
        con.close()
        return result
    else:
        import sqlite3
        con = sqlite3.connect(os.path.join("instance", "app.db"))
        cur = con.execute(sql, args)
        con.commit()
        result = cur.lastrowid
        con.close()
        return result


# ── Static store data (stores stay hardcoded — they rarely change) ─────────────

STORES = [
    {"id": "101", "name": "Riverside Commons", "address": "120 Riverside Dr., Springdale, AR 72762"},
    {"id": "102", "name": "Oak Street Center", "address": "455 Oak St., Rogers, AR 72756"},
    {"id": "103", "name": "Campus Corner", "address": "88 College Ave., Fayetteville, AR 72701"},
    {"id": "104", "name": "Lakeview Center", "address": "2100 Lakeview Blvd., Bentonville, AR 72712"},
    {"id": "105", "name": "Hilltop Square", "address": "710 Hilltop Rd., Joplin, MO 64801"},
]


def _get_supply_products():
    """Loads active supply products from the database."""
    rows = query("SELECT id, name, category, vendor FROM supply_products WHERE active = 1 ORDER BY category, name")
    return [{"id": r["id"], "name": r["name"], "category": r["category"], "vendor": r["vendor"]} for r in rows]


# ── Pages ──────────────────────────────────────────────────────────────────────

@supply_bp.route("/supply-order")
def supply_order():
    products = _get_supply_products()
    return render_template("supply/order.html", stores=STORES, products=products)


# NOTE: the standalone /admin/supply-orders page has been removed. Supply orders
# now appear in the combined GM dashboard at /admin/orders, which reads from the
# /api/admin/supply-orders endpoint below.


# ── Submit API ─────────────────────────────────────────────────────────────────

@supply_bp.route("/api/supply-orders/submit", methods=["POST"])
def submit_supply_order():
    data         = request.get_json(silent=True) or {}
    store_id     = str(data.get("store_id", "")).strip()
    items        = data.get("items") or []
    order_ref    = str(data.get("ref", "")).strip()
    submitted_by = str(data.get("submitted_by", "")).strip()

    if not store_id or not order_ref:
        return jsonify({"error": "Missing store or order reference."}), 400
    if not submitted_by:
        return jsonify({"error": "Please enter your name before submitting."}), 400
    if not items:
        return jsonify({"error": "Order must contain at least one item."}), 400

    store = next((s for s in STORES if s["id"] == store_id), None)
    if not store:
        return jsonify({"error": "Unrecognised store ID."}), 400

    submitted_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        _execute(
            """INSERT INTO supply_orders
               (order_ref, store_id, store_name, store_address, submitted_by,
                submitted_at, item_count, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (order_ref, store["id"], store["name"], store["address"], submitted_by,
             submitted_at, len(items), "Submitted"),
        )
        for item in items:
            _execute(
                """INSERT INTO supply_order_items
                   (order_ref, item_name, category, vendor, quantity, custom_item, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    order_ref,
                    str(item.get("name", "")).strip(),
                    str(item.get("category", "")).strip(),
                    str(item.get("vendor", "")).strip(),
                    max(1, int(item.get("quantity", 1))),
                    1 if item.get("custom") else 0,
                    str(item.get("notes", "")).strip(),
                ),
            )
    except Exception as e:
        print("Supply order error:", str(e))
        if "unique" in str(e).lower() or "duplicate" in str(e).lower():
            return jsonify({"error": "Duplicate order reference. Please try again."}), 409
        return jsonify({"error": f"Failed to save order: {str(e)}"}), 500

    email_config = {
        "RESEND_API_KEY": current_app.config.get("RESEND_API_KEY", ""),
        "GM_EMAIL":       current_app.config.get("GM_EMAIL", ""),
        "MAIL_FROM":      current_app.config.get("MAIL_FROM", "orders@resend.dev"),
    }
    order_data = {
        "order_ref":     order_ref,
        "store_id":      store["id"],
        "store_name":    store["name"],
        "store_address": store["address"],
        "submitted_by":  submitted_by,
        "submitted_at":  submitted_at,
        "item_count":    len(items),
    }
    threading.Thread(
        target=_email_thread,
        args=(order_data, items, email_config),
        daemon=True,
    ).start()

    return jsonify({"order_ref": order_ref, "item_count": len(items)}), 201


def _email_thread(order_data, items, config):
    """Background thread — no Flask context needed, uses _execute directly."""
    sent = send_order_email(order_data, items, config, order_type="supply")
    if sent:
        try:
            _execute(
                "UPDATE supply_orders SET email_sent = 1 WHERE order_ref = ?",
                (order_data["order_ref"],),
            )
        except Exception as e:
            print("Failed to update email_sent:", e)


# ── Admin APIs ─────────────────────────────────────────────────────────────────

@supply_bp.route("/api/admin/supply-orders")
@login_required
def supply_orders_list():
    """
    Returns supply orders for the combined GM dashboard, with the same filter
    parameters the product orders endpoint accepts.
    """
    salon_id  = request.args.get("salon_id", "")
    status    = request.args.get("status", "")
    date_from = request.args.get("date_from", "")
    date_to   = request.args.get("date_to", "")

    sql  = "SELECT * FROM supply_orders WHERE 1 = 1"
    args = []

    # Product orders filter on salons.id; supply orders store the salon *number*
    # in store_id, so translate one to the other.
    if salon_id:
        salon = query("SELECT salon_number FROM salons WHERE id = ?", (salon_id,), one=True)
        if not salon:
            return jsonify([])
        sql  += " AND store_id = ?"
        args += [salon["salon_number"]]

    if status:
        sql  += " AND status = ?"
        args += [status]

    # submitted_at is stored ISO-style (2026-08-02T16:09:23Z), so compare on the
    # date portion only rather than appending a time to the bound.
    if date_from:
        sql  += " AND substr(submitted_at, 1, 10) >= ?"
        args += [date_from]
    if date_to:
        sql  += " AND substr(submitted_at, 1, 10) <= ?"
        args += [date_to]

    sql += " ORDER BY submitted_at DESC"

    orders = [dict(o) for o in query(sql, args)]
    if not orders:
        return jsonify([])

    # Collect distinct vendors and total quantity per order. Done in Python
    # because SQLite and Postgres disagree on string aggregation syntax.
    refs         = [o["order_ref"] for o in orders]
    placeholders = ",".join(["?"] * len(refs))
    item_rows    = query(
        f"SELECT order_ref, vendor, quantity, custom_item "
        f"FROM supply_order_items WHERE order_ref IN ({placeholders})",
        refs,
    )

    vendors_by_ref = {}
    qty_by_ref     = {}
    custom_by_ref  = {}
    for r in item_rows:
        ref    = r["order_ref"]
        vendor = (r["vendor"] or "").strip()
        qty_by_ref[ref] = qty_by_ref.get(ref, 0) + (r["quantity"] or 0)
        if r["custom_item"]:
            custom_by_ref[ref] = True
        # Custom items come through with an em dash placeholder — not a vendor.
        if vendor and vendor != "—":
            vendors_by_ref.setdefault(ref, set()).add(vendor)

    for o in orders:
        ref = o["order_ref"]
        o["vendors"]     = sorted(vendors_by_ref.get(ref, []))
        o["total_qty"]   = qty_by_ref.get(ref, 0)
        o["has_custom"]  = bool(custom_by_ref.get(ref, False))

    return jsonify(orders)


@supply_bp.route("/api/admin/supply-orders/<order_ref>")
@login_required
def supply_order_detail(order_ref):
    order = query(
        "SELECT * FROM supply_orders WHERE order_ref = ?", (order_ref,), one=True
    )
    if not order:
        return jsonify({"error": "Order not found."}), 404
    items = query(
        "SELECT * FROM supply_order_items WHERE order_ref = ? ORDER BY id", (order_ref,)
    )
    return jsonify({"order": order, "items": items})


@supply_bp.route("/admin/supply-orders/<order_ref>/status", methods=["POST"])
@login_required
def update_supply_status(order_ref):
    data       = request.get_json(silent=True) or {}
    new_status = data.get("status", "")

    if new_status not in SUPPLY_STATUSES:
        return jsonify({"error": "Invalid status"}), 400

    order = query("SELECT id FROM supply_orders WHERE order_ref = ?", (order_ref,), one=True)
    if not order:
        return jsonify({"error": "Order not found."}), 404

    execute("UPDATE supply_orders SET status = ? WHERE order_ref = ?", (new_status, order_ref))

    log_admin_action(
        admin_user=session.get("admin_username", "unknown"),
        action="update_supply_order_status",
        details=f"Supply order {order_ref} -> {new_status}",
    )

    return jsonify({"message": "Status updated", "status": new_status})


@supply_bp.route("/admin/supply-orders/<order_ref>/download")
@login_required
def supply_download(order_ref):
    order = query(
        "SELECT * FROM supply_orders WHERE order_ref = ?", (order_ref,), one=True
    )
    if not order:
        return jsonify({"error": "Order not found."}), 404
    items = query(
        "SELECT * FROM supply_order_items WHERE order_ref = ? ORDER BY id", (order_ref,)
    )
    item_list = [
        {**i, "name": i.get("item_name", ""), "custom": bool(i.get("custom_item", 0))}
        for i in items
    ]
    xlsx_bytes = build_xlsx(order, item_list)
    date_str   = order["submitted_at"][:10]
    filename   = f"supply-order-{order['store_name'].replace(' ', '_')}-{date_str}.xlsx"
    return Response(
        xlsx_bytes,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )