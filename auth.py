"""Registration, login and password hashing (PBKDF2, standard library only)."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from typing import Any

from core.database import execute, query_one

_ITERATIONS = 200_000
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), _ITERATIONS)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hmac.compare_digest(hash_password(password, salt), stored)


def normalize_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    return digits


def _public(user: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in user.items() if k != "password_hash"}


def register(name: str, identifier: str, password: str) -> tuple[dict[str, Any] | None, str | None]:
    """Register with an email address *or* phone number. Returns (user, error)."""
    name, identifier = (name or "").strip(), (identifier or "").strip()
    if len(name) < 2:
        return None, "Please enter your name."
    if len(password or "") < 6:
        return None, "Password must be at least 6 characters."

    email = phone = None
    if _EMAIL_RE.match(identifier):
        email = identifier.lower()
    else:
        phone = normalize_phone(identifier)
        if len(phone) < 10:
            return None, "Enter a valid email address or phone number."

    if email and query_one("SELECT id FROM users WHERE email = ?", (email,)):
        return None, "An account with this email already exists."
    if phone and query_one("SELECT id FROM users WHERE phone = ?", (phone,)):
        return None, "An account with this phone number already exists."

    user_id = execute(
        "INSERT INTO users (name, email, phone, password_hash, role) VALUES (?,?,?,?, 'customer')",
        (name, email, phone, hash_password(password)),
    )
    return get_user(user_id), None


def login(identifier: str, password: str) -> tuple[dict[str, Any] | None, str | None]:
    identifier = (identifier or "").strip()
    if not identifier or not password:
        return None, "Enter your email/phone and password."
    if _EMAIL_RE.match(identifier):
        row = query_one("SELECT * FROM users WHERE email = ?", (identifier.lower(),))
    else:
        row = query_one("SELECT * FROM users WHERE phone = ?", (normalize_phone(identifier),))
    if not row or not verify_password(password, row["password_hash"]):
        return None, "Incorrect email/phone or password."
    return _public(row), None


def get_user(user_id: int) -> dict[str, Any] | None:
    row = query_one("SELECT * FROM users WHERE id = ?", (user_id,))
    return _public(row) if row else None


def list_users() -> list[dict[str, Any]]:
    from core.database import query_all

    return query_all("SELECT id, name, email, phone, role, created_at FROM users ORDER BY id DESC")
