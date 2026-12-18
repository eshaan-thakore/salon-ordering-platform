"""
database.py
Uses PostgreSQL on Railway (via DATABASE_URL environment variable).
Falls back to SQLite locally if DATABASE_URL is not set.
"""

import os
import sqlite3
from flask import g, current_app

DATABASE_URL = os.environ.get("DATABASE_URL", "")

# Railway provides postgres:// but psycopg2 needs postgresql://
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

USE_POSTGRES = bool(DATABASE_URL)

if USE_POSTGRES:
    import psycopg2
    import psycopg2.extras


def get_db():
    if "db" not in g:
        if USE_POSTGRES:
            conn = psycopg2.connect(DATABASE_URL)
            conn.autocommit = False
            g.db = conn
        else:
            g.db = sqlite3.connect(
                current_app.config["DATABASE"],
                detect_types=sqlite3.PARSE_DECLTYPES,
            )
            g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def _dictify(rows, cur):
    """Convert psycopg2 rows to dicts."""
    if not rows:
        return []
    cols = [desc[0] for desc in cur.description]
    return [dict(zip(cols, row)) for row in rows]


def query(sql, args=(), one=False):
    """Run a SELECT. Returns one row or a list of rows."""
    if USE_POSTGRES:
        sql = sql.replace("?", "%s")
        cur = get_db().cursor()
        cur.execute(sql, args)
        rows = _dictify(cur.fetchall(), cur)
        return rows[0] if one and rows else rows
    else:
        cur = get_db().execute(sql, args)
        rows = cur.fetchall()
        if rows and isinstance(rows[0], sqlite3.Row):
            rows = [dict(r) for r in rows]
        return rows[0] if one and rows else rows


def _sanitize_args(args):
    """Convert Python booleans to integers for PostgreSQL integer columns."""
    return tuple(int(a) if isinstance(a, bool) else a for a in args)


def execute(sql, args=()):
    """Run an INSERT / UPDATE / DELETE. Returns the cursor."""
    db = get_db()
    if USE_POSTGRES:
        sql  = sql.replace("?", "%s")
        args = _sanitize_args(args)
        if sql.strip().upper().startswith("INSERT"):
            sql = sql.rstrip().rstrip(";") + " RETURNING id"
        cur = db.cursor()
        cur.execute(sql, args)
        db.commit()
        return cur
    else:
        cur = db.execute(sql, args)
        db.commit()
        return cur