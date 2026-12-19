"""Idempotent seed data: design templates, admin account, sample products."""
from __future__ import annotations

from config import get_settings
from core import storage
from core.auth import hash_password
from core.database import execute, get_conn, query_one


def seed_templates() -> None:
    from ai.templates import DEFAULT_TEMPLATES

    with get_conn() as conn:
        if conn.execute("SELECT COUNT(*) FROM design_templates").fetchone()[0]:
            return
        for t in DEFAULT_TEMPLATES:
            conn.execute(
                "INSERT INTO design_templates (key, name, description, prompt_hint, style, enabled, sort_order)"
                " VALUES (?,?,?,?,?,1,?)",
                (t["key"], t["name"], t["description"], t["prompt_hint"], t["style"], t["sort_order"]),
            )


def seed_admin() -> None:
    s = get_settings()
    if query_one("SELECT id FROM users WHERE role = 'admin'"):
        return
    execute(
        "INSERT INTO users (name, email, password_hash, role) VALUES (?,?,?, 'admin')",
        ("Administrator", s.admin_email, hash_password(s.admin_password)),
    )


def seed_products() -> None:
    from core.sample_data import SAMPLE_PRODUCTS

    if query_one("SELECT id FROM products LIMIT 1"):
        return
    for p in SAMPLE_PRODUCTS:
        rel = storage.save_image(p["make"](), "uploads")
        execute(
            "INSERT INTO products (name, category, fabric_type, color, pattern, price, description,"
            " in_stock, image_path, fabric_image_path) VALUES (?,?,?,?,?,?,?,1,?,?)",
            (p["name"], "Unstitched 3PC", p["fabric_type"], p["color"], p["pattern"],
             p["price"], p["description"], rel, rel),
        )


def seed_all() -> None:
    seed_templates()
    seed_admin()
    seed_products()
