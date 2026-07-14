"""
auth.py
=======
SQLite-based admin authentication for Bali Archief.

Creates a single-user admin account stored in data/admin.db.
Uses Werkzeug password hashing (bcrypt-like PBKDF2).

First-run: if no admin exists, one is created automatically
using the ADMIN_USERNAME and ADMIN_PASSWORD environment variables
(defaults: admin / baliarchief-admin).

Usage:
    from auth import init_db, get_admin, verify_password, change_password
"""

import os
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH  = os.path.join(BASE_DIR, "data", "admin.db")


def _conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    return sqlite3.connect(DB_PATH)


def init_db():
    """Create tables and seed default admin if none exists."""
    with _conn() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS admin_user (
                id       INTEGER PRIMARY KEY,
                username TEXT    NOT NULL UNIQUE,
                password TEXT    NOT NULL
            )
        """)
        c.commit()
        row = c.execute("SELECT id FROM admin_user LIMIT 1").fetchone()
        if not row:
            default_user = os.environ.get("ADMIN_USERNAME", "admin")
            default_pass = os.environ.get("ADMIN_PASSWORD", "baliarchief-admin")
            c.execute(
                "INSERT INTO admin_user (username, password) VALUES (?, ?)",
                (default_user, generate_password_hash(default_pass))
            )
            c.commit()


def get_admin(username: str) -> dict | None:
    with _conn() as c:
        row = c.execute(
            "SELECT id, username, password FROM admin_user WHERE username=?",
            (username,)
        ).fetchone()
    if not row:
        return None
    return {"id": row[0], "username": row[1], "password": row[2]}


def verify_password(username: str, password: str) -> bool:
    admin = get_admin(username)
    if not admin:
        return False
    return check_password_hash(admin["password"], password)


def change_password(username: str, new_password: str) -> bool:
    hashed = generate_password_hash(new_password)
    with _conn() as c:
        c.execute(
            "UPDATE admin_user SET password=? WHERE username=?",
            (hashed, username)
        )
        c.commit()
    return True
