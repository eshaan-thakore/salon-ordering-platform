"""
app/auth.py
Single-admin session-based authentication.
Credentials live only in Railway environment variables — never in code or GitHub.
"""

import os
from functools import wraps
from datetime import timedelta

from flask import Blueprint, render_template, request, redirect, url_for, session, current_app
from werkzeug.security import check_password_hash

auth_bp = Blueprint("auth", __name__)


def _safe_next(target):
    """Only follow `next` if it is a path on this site, never another domain."""
    if target and target.startswith("/") and not target.startswith("//") and "\\" not in target:
        return target
    return url_for("admin.orders")


def login_required(view_func):
    """Decorator — redirects to login page if no valid session exists."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("auth.login", next=request.path))
        return view_func(*args, **kwargs)
    return wrapped


@auth_bp.route("/admin/login", methods=["GET", "POST"])
def login():
    error = None

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        correct_username = current_app.config.get("ADMIN_USERNAME", "")
        correct_hash      = current_app.config.get("ADMIN_PASSWORD_HASH", "")

        if (
            correct_username
            and correct_hash
            and username == correct_username
            and check_password_hash(correct_hash, password)
        ):
            session.permanent = True
            session["admin_logged_in"] = True
            session["admin_username"]  = username

            return redirect(_safe_next(request.args.get("next")))
        else:
            error = "Incorrect username or password."

    return render_template("admin/login.html", error=error)


@auth_bp.route("/admin/logout")
def logout():
    session.pop("admin_logged_in", None)
    session.pop("admin_username", None)
    return redirect(url_for("auth.login"))