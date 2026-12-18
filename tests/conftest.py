import os
import shutil
import sys
from pathlib import Path

import pytest
from werkzeug.security import generate_password_hash

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

ORIGIN = {"Origin": "http://localhost"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    """A fresh app with its own SQLite database, seeded with the demo data."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.chdir(tmp_path)
    shutil.copytree(ROOT / "data", tmp_path / "data")

    from app.models import init_db
    import load_db, seed_salons, seed_supply_products
    init_db()
    load_db.load_products()
    seed_salons.seed()
    seed_supply_products.migrate()

    from app import create_app
    app = create_app()
    app.config.update(
        TESTING=True,
        DATABASE=str(tmp_path / "instance" / "app.db"),
        ADMIN_USERNAME="admin",
        ADMIN_PASSWORD_HASH=generate_password_hash("test-password"),
        RESEND_API_KEY="",
    )
    return app.test_client()


@pytest.fixture
def admin(client):
    r = client.post("/admin/login", data={"username": "admin", "password": "test-password"}, headers=ORIGIN)
    assert r.status_code == 302
    return client
