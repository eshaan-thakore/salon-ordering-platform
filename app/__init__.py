import os
from urllib.parse import urlparse

from flask import Flask, session, request, abort
from config import Config
from app.database import close_db


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    os.makedirs(app.instance_path, exist_ok=True)
    app.teardown_appcontext(close_db)

    @app.before_request
    def block_cross_site_posts():
        """CSRF protection: a POST must come from a page on this same site.

        Browsers attach an Origin (or Referer) header to POST requests, so a
        form or script on another website is rejected here before any route runs.
        """
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            source = request.headers.get("Origin") or request.headers.get("Referer")
            allowed = {request.host, request.headers.get("X-Forwarded-Host", "")}
            if not source or urlparse(source).netloc not in allowed:
                abort(403)

    @app.before_request
    def make_session_permanent():
        session.permanent = True

    # Register route blueprints
    from app.routes.catalog import catalog_bp
    from app.routes.cart import cart_bp
    from app.routes.checkout import checkout_bp
    from app.routes.admin import admin_bp
    from app.routes.supply import supply_bp
    from app.auth import auth_bp

    app.register_blueprint(catalog_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(checkout_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(supply_bp)
    app.register_blueprint(auth_bp)

    return app