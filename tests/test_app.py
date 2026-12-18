from conftest import ORIGIN


def first_salon_id(client):
    import sqlite3
    con = sqlite3.connect("instance/app.db")
    return con.execute("SELECT id FROM salons ORDER BY id LIMIT 1").fetchone()[0]


def product(client, name_part):
    import sqlite3
    con = sqlite3.connect("instance/app.db")
    row = con.execute("SELECT id, cost FROM products WHERE product_name LIKE ? LIMIT 1",
                      (f"%{name_part}%",)).fetchone()
    return {"id": row[0], "cost": row[1]}


def submit(client, salon_id, cart):
    return client.post("/api/orders/submit", headers=ORIGIN, json={
        "salon_id": salon_id, "order_creator_name": "Test Manager",
        "order_creator_email": "manager@example.com", "cart": cart})


# --- Pages -----------------------------------------------------------------

def test_public_pages_load(client):
    for path in ("/", "/catalog", "/cart"):
        assert client.get(path).status_code == 200, path


def test_admin_pages_require_login(client):
    r = client.get("/admin/orders")
    assert r.status_code == 302 and "/admin/login" in r.headers["Location"]


# --- Ordering and budgets ----------------------------------------------------

def test_cart_add(client):
    p = product(client, "Shampoo")
    r = client.post("/api/cart/add", json={"id": p["id"], "quantity": 2}, headers=ORIGIN)
    assert r.status_code == 200 and r.get_json()["cart_count"] == 1


def test_order_within_budget_is_submitted(client):
    p = product(client, "Shampoo")
    r = submit(client, first_salon_id(client), {str(p["id"]): {"quantity": 2}})
    body = r.get_json()
    assert r.status_code == 200
    assert body["status"] == "Submitted"
    assert body["subtotal"] == round(2 * p["cost"], 2)
    assert body["budget_after_order"] == round(300 - body["subtotal"], 2)


def test_server_recalculates_prices(client):
    """A client cannot change the price: totals come from the database."""
    p = product(client, "Shampoo")
    r = submit(client, first_salon_id(client), {str(p["id"]): {"quantity": 1, "cost": 0.01}})
    assert r.get_json()["subtotal"] == round(p["cost"], 2)


def test_order_over_budget_needs_approval(client):
    p = product(client, "Shear")
    qty = int(300 // p["cost"]) + 1
    body = submit(client, first_salon_id(client), {str(p["id"]): {"quantity": qty}}).get_json()
    assert body["status"] == "Pending GM Approval"
    assert body["budget_after_order"] < 0


def test_budget_carries_across_orders(client):
    sid = first_salon_id(client)
    p = product(client, "Shampoo")
    first = submit(client, sid, {str(p["id"]): {"quantity": 1}}).get_json()
    second = submit(client, sid, {str(p["id"]): {"quantity": 1}}).get_json()
    assert second["budget_before_order"] == first["budget_after_order"]


def test_order_requires_name_and_email(client):
    r = client.post("/api/orders/submit", headers=ORIGIN,
                    json={"salon_id": 1, "cart": {"1": {"quantity": 1}}})
    assert r.status_code == 400


# --- Supply orders ----------------------------------------------------------

def test_supply_order_submit(client):
    r = client.post("/api/supply-orders/submit", headers=ORIGIN, json={
        "store_id": "101", "ref": "TEST-001", "submitted_by": "Test Manager",
        "items": [{"name": "Copy paper", "category": "General Supplies",
                   "vendor": "Warehouse Club", "quantity": 2}]})
    assert r.status_code == 201, r.get_json()
    assert r.get_json() == {"order_ref": "TEST-001", "item_count": 1}


def test_supply_order_rejects_unknown_store(client):
    r = client.post("/api/supply-orders/submit", headers=ORIGIN, json={
        "store_id": "999", "ref": "TEST-002", "submitted_by": "x",
        "items": [{"name": "Pens", "quantity": 1}]})
    assert r.status_code == 400


# --- Security ---------------------------------------------------------------

def test_cross_site_post_blocked(client):
    p = product(client, "Shampoo")
    r = client.post("/api/cart/add", json={"id": p["id"], "quantity": 1},
                    headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_post_without_origin_blocked(client):
    assert client.post("/api/cart/clear").status_code == 403


def test_login_redirect_stays_on_site(client):
    for bad in ("//evil.example/x", "https://evil.example"):
        r = client.post(f"/admin/login?next={bad}", headers=ORIGIN,
                        data={"username": "admin", "password": "test-password"})
        assert r.headers["Location"].endswith("/admin/orders"), bad


def test_wrong_password_rejected(client):
    r = client.post("/admin/login", headers=ORIGIN, data={"username": "admin", "password": "nope"})
    assert r.status_code == 200 and b"Incorrect" in r.data


def test_admin_dashboard_after_login(admin):
    assert admin.get("/admin/orders").status_code == 200
    assert admin.get("/admin/settings").status_code == 200
