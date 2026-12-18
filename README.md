# Multi-Store Salon Ordering Platform

A web app that lets salon managers order products and supplies against a monthly budget, and gives the general manager one dashboard to review, approve and track every order.

This is a public case study of a system I built in 2026 that is in use at a five-location salon franchise. The real deployment stays private. This version has the same code and features, with **fictional stores, products, vendors and prices**.

![GM dashboard](docs/screenshots/admin_orders.png)

## The problem

Several stores order from one long supplier order form, each store has a monthly budget, and one general manager has to review everything. The supplier sheet itself is messy: duplicate rows, two products sharing one item number, and minimum order quantities written into product names.

## What it does

| For salon managers | For the general manager |
|---|---|
| Pick a store, search and filter the product catalog | Dashboard of all product and supply orders, filterable by store, status and date |
| Live budget bar: monthly budget, used, cart, remaining | Orders over budget arrive as **Pending GM Approval** |
| Cart and checkout with server-side price check | Order detail with line items and unit-cost snapshots |
| Separate supply order form (cleaning, office, general) | Edit budgets, add or retire products, import catalogs from Excel |
| Order confirmation, plus an email with an Excel attachment | Price-change review queue and an audit log of admin actions |

## How it works

```mermaid
flowchart LR
    M[Salon manager] -->|browse, cart, checkout| W[Flask app]
    G[General manager] -->|login| W
    W --> DB[(PostgreSQL in production<br/>SQLite locally)]
    W -->|order + .xlsx| E[Resend email API]
    X[Supplier Excel sheet] -->|import + clean| W
```

- **Backend:** Python, Flask blueprints (catalog, cart, checkout, supply, admin, auth)
- **Database:** PostgreSQL on Railway in production, SQLite fallback for local use, same SQL for both
- **Budgets:** every order total is recalculated from database prices, so a manager's browser cannot change what an order costs. Totals are checked against the store's monthly budget, and orders that go over are held for approval.
- **Catalog import:** reads the supplier's Excel order form, detects category header rows, removes exact duplicate rows, and keeps (but reports) products that share an item number, since those are different products the GM must pick between.
- **Email:** sent in a background thread with an Excel copy of the order, so a slow email service never blocks checkout.
- **Security:** hashed admin password from environment variables, session cookies set to HttpOnly and SameSite=Lax, a cross-site request check on every POST, and a login redirect that only stays on this site.

## Screenshots

| Catalog with live budget | Cart |
|---|---|
| ![Catalog](docs/screenshots/catalog.png) | ![Cart](docs/screenshots/cart.png) |
| **Supply order** | **Admin settings** |
| ![Supply order](docs/screenshots/supply_order.png) | ![Settings](docs/screenshots/admin_settings.png) |

## Run it locally

Requires Python 3.11 or newer.

```bash
pip install -r requirements.txt
cp .env.example .env              # then fill in SECRET_KEY
python scripts/generate_admin_hash.py   # paste the hash into .env

python app/models.py              # create the SQLite database
python scripts/load_db.py         # load data/products.csv
python scripts/seed_salons.py     # 5 demo stores with $300 monthly budgets
python scripts/seed_supply_products.py
python run.py                     # http://localhost:5000
```

To rebuild the product catalog from the sample supplier sheet:

```bash
python scripts/make_sample_catalog.py   # fictional supplier form with duplicates and shared IDs
python scripts/import_catalog.py        # cleans it into data/products.csv and data/import_summary.txt
```

## Tests

```bash
pytest
```

15 tests run the whole app against a fresh database: pages, cart, checkout, budget math, over-budget approval, server-side price recalculation, supply orders, admin login, and the security checks. Writing them caught a real bug: a fresh install could not save supply orders, because two columns had been added to the production database by a one-time migration but never to the base schema. That is fixed here.

## What is different from production

- Stores, products, item numbers, vendors and prices are fictional
- One-time production migration scripts are left out; the schema already includes their columns
- Order emails are skipped unless you add your own Resend key

## Known limitations

- Product order dates use server local time while supply order dates use UTC, so the two can differ by a day near midnight
- Stores for the supply form are defined in code rather than in the database
- No automated deployment pipeline; production deploys straight from the main branch on Railway
