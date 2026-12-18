from flask import Blueprint, render_template, request, jsonify
from app.database import query

catalog_bp = Blueprint("catalog", __name__)


@catalog_bp.route("/")
def home():
    return render_template("home.html")


@catalog_bp.route("/catalog")
def catalog():
    salons     = query("SELECT id, salon_number, salon_name FROM salons WHERE active = 1 ORDER BY salon_name")
    categories = query("SELECT DISTINCT category FROM products WHERE active = 1 ORDER BY category")
    unit_types = query("SELECT DISTINCT unit_type FROM products WHERE active = 1 ORDER BY unit_type")
    return render_template("catalog.html", salons=salons, categories=categories, unit_types=unit_types)


@catalog_bp.route("/api/products/search")
def search_products():
    q         = request.args.get("q", "").strip()
    category  = request.args.get("category", "").strip()
    unit_type = request.args.get("unit_type", "").strip()

    sql  = "SELECT id, product_id, product_name, category, unit_type, cost FROM products WHERE active = 1"
    args = []

    if q:
        sql  += " AND (product_name LIKE ? OR product_id LIKE ?)"
        args += [f"%{q}%", f"%{q}%"]
    if category:
        sql  += " AND category = ?"
        args += [category]
    if unit_type:
        sql  += " AND unit_type = ?"
        args += [unit_type]

    sql += " ORDER BY category, product_name LIMIT 200"

    rows = query(sql, args)
    products = [
        {
            "id":           r["id"],
            "product_id":   r["product_id"],
            "product_name": r["product_name"],
            "category":     r["category"],
            "unit_type":    r["unit_type"],
            "cost":         r["cost"],
        }
        for r in rows
    ]
    return jsonify(products)


@catalog_bp.route("/api/salons/<int:salon_id>/budget")
def salon_budget(salon_id):
    today = __import__("datetime").date.today()
    row = query(
        """
        SELECT s.salon_name, s.salon_number, s.salon_address, s.budget_amount,
               sb.used_amount, sb.remaining_amount
        FROM salons s
        LEFT JOIN salon_budgets sb
               ON sb.salon_id = s.id
              AND sb.period_start <= ? AND sb.period_end >= ?
        WHERE s.id = ?
        """,
        (today.isoformat(), today.isoformat(), salon_id),
        one=True,
    )
    if not row:
        return jsonify({"error": "Salon not found"}), 404

    return jsonify({
        "salon_name":     row["salon_name"],
        "salon_number":   row["salon_number"],
        "salon_address":  row["salon_address"] or "",
        "budget_amount":  row["budget_amount"],
        "used_amount":    row["used_amount"] or 0,
        "remaining":      row["remaining_amount"] or row["budget_amount"],
    })