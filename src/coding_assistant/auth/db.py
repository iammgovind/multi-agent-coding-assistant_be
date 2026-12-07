import sqlite3
from pathlib import Path
from typing import Any

from coding_assistant.config import get_settings


def _get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or get_settings().database_path
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | None = None) -> None:
    """Initialize SQLite database tables and seed default admin user."""
    conn = _get_connection(db_path)
    try:
        with conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT UNIQUE NOT NULL,
                    hashed_password TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
                """
            )
    finally:
        conn.close()
    seed_default_user(db_path)


def seed_default_user(db_path: Path | None = None) -> None:
    """Seed the default admin user if not already present."""
    admin_email = "admin@ai.com"
    conn = _get_connection(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id FROM users WHERE email = ?", (admin_email,))
        if cursor.fetchone() is None:
            from coding_assistant.auth.security import hash_password

            hashed = hash_password("Admin@123")
            with conn:
                conn.execute(
                    "INSERT INTO users (email, hashed_password) VALUES (?, ?)",
                    (admin_email, hashed),
                )
    finally:
        conn.close()


def get_user_by_email(email: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Find a user by email address."""
    init_db(db_path)
    conn = _get_connection(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, email, hashed_password, created_at FROM users WHERE email = ?",
            (email.lower(),),
        )
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_user_by_id(user_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """Find a user by ID."""
    init_db(db_path)
    conn = _get_connection(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            "SELECT id, email, hashed_password, created_at FROM users WHERE id = ?",
            (user_id,),
        )
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_user(email: str, hashed_password: str, db_path: Path | None = None) -> dict[str, Any]:
    """Create a new user record."""
    init_db(db_path)
    conn = _get_connection(db_path)
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                "INSERT INTO users (email, hashed_password) VALUES (?, ?)",
                (email.lower(), hashed_password),
            )
            user_id = cursor.lastrowid
        return {
            "id": user_id,
            "email": email.lower(),
        }
    finally:
        conn.close()
