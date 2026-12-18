"""
INSTRUCTIONS:

1. Add this table to your SCHEMA string in app/models.py, anywhere among the
   other CREATE TABLE statements:

CREATE TABLE IF NOT EXISTS audit_log (
    id          {PK},
    admin_user  TEXT    NOT NULL,
    action      TEXT    NOT NULL,
    details     TEXT,
    created_at  TEXT    NOT NULL
);

2. Add this helper function to app/database.py (paste at the bottom of the file):
"""

import os
from datetime import datetime


def log_admin_action(admin_user: str, action: str, details: str = ""):
    """
    Writes one row to audit_log. Safe to call from any route.
    Uses a direct connection so it never depends on Flask app context.
    """
    DATABASE_URL = os.environ.get("DATABASE_URL", "")
    if DATABASE_URL.startswith("postgres://"):
        DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

    now = datetime.now().isoformat(sep=" ", timespec="seconds")

    try:
        if DATABASE_URL:
            import psycopg2
            con = psycopg2.connect(DATABASE_URL)
            cur = con.cursor()
            cur.execute(
                "INSERT INTO audit_log (admin_user, action, details, created_at) VALUES (%s, %s, %s, %s)",
                (admin_user, action, details, now),
            )
            con.commit()
            con.close()
        else:
            import sqlite3
            con = sqlite3.connect(os.path.join("instance", "app.db"))
            con.execute(
                "INSERT INTO audit_log (admin_user, action, details, created_at) VALUES (?, ?, ?, ?)",
                (admin_user, action, details, now),
            )
            con.commit()
            con.close()
    except Exception as e:
        print("Failed to write audit log:", e)