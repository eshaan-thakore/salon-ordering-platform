from flask import Blueprint, render_template, request, jsonify
from app.database import query, execute
from app.email_service import send_order_email
from datetime import datetime, date
import logging

logger = logging.getLogger(__name__)

checkout_bp = Blueprint("checkout", __name__)


@checkout_bp.route("/checkout")
def checkout():
    return render_template("checkout.html")


@checkout_bp.route("/confirmation")
def confirmation():
    return render_template("confirmation.html")


@checkout_bp.route("/api/orders/submit", methods=["POST"])
def submit_order():
    data = request.get_json()

    salon_id    = data.get("salon_id")
    creator     = data.get("order_creator_name", "").strip()
    email       = data.get("order_creator_email", "").strip()
    notes       = data.get("notes", "").strip()
    cart        = data.get("cart", {})

    # Basic validation
    if not salon_id:
        return jsonify({"error": "No salon selected."}), 400
    if not creator or not email:
        return jsonify({"error": "Name and email are required."}), 400
    if not cart:
        return jsonify({"error": "Your cart is empty."}), 400

    # Load salon + current budget from DB (never trust frontend totals)
    today = date.today().isoformat()
    salon = query(
        """
        SELECT s.id, s.salon_name, s.salon_number, s.salon_address, s.budget_amount,
               sb.id as budget_id, sb.used_amount, sb.remaining_amount
        FROM salons s
        LEFT JOIN salon_budgets sb
               ON sb.salon_id = s.id
              AND sb.period_start <= ? AND sb.period_end >= ?
        WHERE s.id = ?
        """,
        (today, today, salon_id),
        one=True,
    )
    if not salon:
        return jsonify({"error": "Salon not found."}), 404

    # Recalculate every line total from DB prices
    subtotal   = 0.0
    line_items = []

    for internal_id, item in cart.items():
        product = query(
            "SELECT id, product_id, product_name, category, unit_type, cost FROM products WHERE id = ?",
            (internal_id,),
            one=True,
        )
        if not product:
            continue
        qty        = max(1, int(item.get("quantity", 1)))
        line_total = round(product["cost"] * qty, 2)
        subtotal  += line_total
        line_items.append({
            "product_internal_id":   product["id"],
            "product_id":            product["product_id"],
            "product_name_snapshot": product["product_name"],
            "category_snapshot":     product["category"],
            "unit_type_snapshot":    product["unit_type"],
            "unit_cost_snapshot":    product["cost"],
            "quantity":              qty,
            "line_total":            line_total,
        })

    subtotal = round(subtotal, 2)

    # Determine budget impact and status
    remaining_before = salon["remaining_amount"] if salon["remaining_amount"] is not None else salon["budget_amount"]
    remaining_after  = round(remaining_before - subtotal, 2)
    status           = "Submitted" if remaining_after >= 0 else "Pending GM Approval"

    # Save order
    now = datetime.now().isoformat(sep=" ", timespec="seconds")
    cur = execute(
        """
        INSERT INTO orders
            (salon_id, order_creator_name, order_creator_email, submitted_at,
             status, subtotal, budget_before_order, budget_after_order, notes)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (salon_id, creator, email, now, status, subtotal,
         remaining_before, remaining_after, notes),
    )
    # PostgreSQL returns id via RETURNING; SQLite uses lastrowid
    if cur.description:
        order_id = cur.fetchone()[0]
    else:
        order_id = cur.lastrowid

    # Save order items
    for item in line_items:
        execute(
            """
            INSERT INTO order_items
                (order_id, product_internal_id, product_id, product_name_snapshot,
                 category_snapshot, unit_type_snapshot, unit_cost_snapshot,
                 quantity, line_total)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (order_id, item["product_internal_id"], item["product_id"],
             item["product_name_snapshot"], item["category_snapshot"],
             item["unit_type_snapshot"], item["unit_cost_snapshot"],
             item["quantity"], item["line_total"]),
        )

    # Update salon budget used/remaining
    if salon["budget_id"]:
        execute(
            """
            UPDATE salon_budgets
               SET used_amount      = used_amount + ?,
                   remaining_amount = remaining_amount - ?
             WHERE id = ?
            """,
            (subtotal, subtotal, salon["budget_id"]),
        )

    # Build the full order dict for the email (order is saved — email failure is non-fatal)
    order_for_email = {
        "id":                  order_id,
        "salon_name":          salon["salon_name"],
        "salon_number":        salon["salon_number"],
        "salon_address":       salon["salon_address"] or "",
        "order_creator_name":  creator,
        "order_creator_email": email,
        "submitted_at":        now,
        "status":              status,
        "subtotal":            subtotal,
        "budget_amount":       salon["budget_amount"],
        "used_before":         salon["used_amount"] or 0,
        "budget_after_order":  remaining_after,
        "notes":               notes,
    }
    # Grab config values while still inside app context
    from flask import current_app
    email_config = {
        "RESEND_API_KEY": current_app.config.get("RESEND_API_KEY", ""),
        "GM_EMAIL":       current_app.config.get("GM_EMAIL", ""),
        "MAIL_FROM":      current_app.config.get("MAIL_FROM", "orders@resend.dev"),
    }

    # Send email in background thread — order is already saved, email failure is non-fatal
    import threading
    email_thread = threading.Thread(
        target=send_order_email,
        args=(order_for_email, line_items, email_config),
        daemon=True,
    )
    email_thread.start()

    return jsonify({
        "id":                  order_id,
        "salon_name":          salon["salon_name"],
        "salon_number":        salon["salon_number"],
        "order_creator_name":  creator,
        "subtotal":            subtotal,
        "budget_before_order": remaining_before,
        "budget_after_order":  remaining_after,
        "status":              status,
    })