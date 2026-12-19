"""Products, design templates and favourites."""
from __future__ import annotations

from typing import Any

from core.database import execute, get_conn, query_all, query_one

FABRIC_TYPES = ["Lawn", "Cotton", "Chiffon", "Silk", "Linen", "Cambric", "Khaddar", "Organza", "Velvet", "Other"]
PATTERNS = ["Printed", "Floral", "Geometric", "Striped", "Embroidered", "Plain", "Paisley", "Abstract"]


# ---------------------------------------------------------------- products
def list_products(search: str = "", fabric_type: str = "All", in_stock_only: bool = False) -> list[dict[str, Any]]:
    sql, params = "SELECT * FROM products WHERE 1=1", []
    if search.strip():
        sql += " AND (name LIKE ? OR color LIKE ? OR pattern LIKE ? OR description LIKE ?)"
        params += [f"%{search.strip()}%"] * 4
    if fabric_type and fabric_type != "All":
        sql += " AND fabric_type = ?"
        params.append(fabric_type)
    if in_stock_only:
        sql += " AND in_stock = 1"
    return query_all(sql + " ORDER BY id DESC", params)


def get_product(product_id: int) -> dict[str, Any] | None:
    return query_one("SELECT * FROM products WHERE id = ?", (product_id,))


def add_product(data: dict[str, Any]) -> int:
    return execute(
        "INSERT INTO products (name, category, fabric_type, color, pattern, price, description, pieces,"
        " in_stock, image_path, fabric_image_path) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (data["name"].strip(), data.get("category", "Unstitched 3PC"), data["fabric_type"], data.get("color", ""),
         data["pattern"], float(data["price"]), data.get("description", ""),
         data.get("pieces", "Shirt, Trouser, Dupatta"), int(bool(data.get("in_stock", True))),
         data["image_path"], data.get("fabric_image_path") or data["image_path"]),
    )


def update_product(product_id: int, data: dict[str, Any]) -> None:
    allowed = ["name", "category", "fabric_type", "color", "pattern", "price", "description",
               "pieces", "in_stock", "image_path", "fabric_image_path"]
    fields = {k: v for k, v in data.items() if k in allowed}
    if not fields:
        return
    if "image_path" in fields or "fabric_image_path" in fields:
        fields["analysis_json"] = None  # fabric changed -> invalidate cached analysis
        fields["analysis_key"] = None
    sets = ", ".join(f"{k} = ?" for k in fields)
    execute(f"UPDATE products SET {sets} WHERE id = ?", [*fields.values(), product_id])


def delete_product(product_id: int) -> None:
    execute("DELETE FROM products WHERE id = ?", (product_id,))


def save_analysis(product_id: int, analysis_json: str, key: str) -> None:
    execute("UPDATE products SET analysis_json = ?, analysis_key = ? WHERE id = ?",
            (analysis_json, key, product_id))


# --------------------------------------------------------------- templates
def list_templates(enabled_only: bool = True) -> list[dict[str, Any]]:
    sql = "SELECT * FROM design_templates"
    if enabled_only:
        sql += " WHERE enabled = 1"
    return query_all(sql + " ORDER BY sort_order, id")


def save_template(template_id: int | None, data: dict[str, Any]) -> None:
    values = (data["name"].strip(), data.get("description", ""), data.get("prompt_hint", ""),
              data["style"], int(bool(data.get("enabled", True))), int(data.get("sort_order", 0)))
    if template_id is None:
        key = "".join(c if c.isalnum() else "_" for c in data["name"].strip().lower()).strip("_") or "design"
        base, n = key, 1
        while query_one("SELECT id FROM design_templates WHERE key = ?", (key,)):
            n += 1
            key = f"{base}_{n}"
        execute("INSERT INTO design_templates (name, description, prompt_hint, style, enabled, sort_order, key)"
                " VALUES (?,?,?,?,?,?,?)", (*values, key))
    else:
        execute("UPDATE design_templates SET name=?, description=?, prompt_hint=?, style=?, enabled=?,"
                " sort_order=? WHERE id=?", (*values, template_id))


# --------------------------------------------------------------- favorites
def is_favorite(user_id: int, product_id: int) -> bool:
    return query_one("SELECT 1 AS x FROM favorites WHERE user_id=? AND product_id=?", (user_id, product_id)) is not None


def toggle_favorite(user_id: int, product_id: int) -> bool:
    """Toggle and return the new state (True = now a favourite)."""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM favorites WHERE user_id=? AND product_id=?", (user_id, product_id))
        if cur.rowcount:
            return False
        conn.execute("INSERT INTO favorites (user_id, product_id) VALUES (?,?)", (user_id, product_id))
        return True


def list_favorites(user_id: int) -> list[dict[str, Any]]:
    return query_all("SELECT p.* FROM products p JOIN favorites f ON f.product_id = p.id"
                     " WHERE f.user_id = ? ORDER BY p.id DESC", (user_id,))
