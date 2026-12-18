from flask import Blueprint, render_template, session, jsonify, request
from app.database import query

cart_bp = Blueprint("cart", __name__)


def get_cart():
    return session.get("cart", {})


def save_cart(cart):
    session["cart"] = cart
    session.modified = True


@cart_bp.route("/cart")
def cart():
    return render_template("cart.html")


@cart_bp.route("/api/cart", methods=["GET"])
def get_cart_api():
    return jsonify(get_cart())


@cart_bp.route("/api/cart/add", methods=["POST"])
def add_to_cart():
    data = request.get_json()
    internal_id = str(data.get("id"))
    quantity    = int(data.get("quantity", 1))

    if quantity < 1:
        return jsonify({"error": "Quantity must be at least 1"}), 400

    product = query(
        "SELECT id, product_id, product_name, category, unit_type, cost FROM products WHERE id = ?",
        (internal_id,),
        one=True,
    )
    if not product:
        return jsonify({"error": "Product not found"}), 404

    cart = get_cart()
    if internal_id in cart:
        cart[internal_id]["quantity"] += quantity
    else:
        cart[internal_id] = {
            "id":           product["id"],
            "product_id":   product["product_id"],
            "product_name": product["product_name"],
            "category":     product["category"],
            "unit_type":    product["unit_type"],
            "cost":         product["cost"],
            "quantity":     quantity,
        }

    save_cart(cart)
    return jsonify({"message": "Added", "cart_count": len(cart)})


@cart_bp.route("/api/cart/update", methods=["POST"])
def update_cart():
    data        = request.get_json()
    internal_id = str(data.get("id"))
    quantity    = int(data.get("quantity", 0))

    cart = get_cart()
    if internal_id not in cart:
        return jsonify({"error": "Item not in cart"}), 404

    if quantity < 1:
        del cart[internal_id]
    else:
        cart[internal_id]["quantity"] = quantity

    save_cart(cart)
    return jsonify({"message": "Updated", "cart_count": len(cart)})


@cart_bp.route("/api/cart/remove", methods=["POST"])
def remove_from_cart():
    data        = request.get_json()
    internal_id = str(data.get("id"))
    cart        = get_cart()
    cart.pop(internal_id, None)
    save_cart(cart)
    return jsonify({"message": "Removed", "cart_count": len(cart)})


@cart_bp.route("/api/cart/clear", methods=["POST"])
def clear_cart():
    save_cart({})
    return jsonify({"message": "Cart cleared"})
