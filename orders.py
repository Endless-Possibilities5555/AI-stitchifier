"""Shopping cart and orders."""
from __future__ import annotations

from typing import Any

from core.database import execute, get_conn, query_all, query_one

PAYMENT_METHODS = ["Cash on Delivery", "Bank Transfer (manual)", "Card (demo - no real charge)"]
ORDER_STATUSES = ["Pending", "Confirmed", "Shipped", "Delivered", "Cancelled"]


def add_to_cart(user_id: int, product_id: int, quantity: int = 1,
                request_id: int | None = None, design_key: str | None = None) -> None:
    """Add the original unstitched product. The design is only a reference."""
    quantity = max(1, int(quantity))
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id FROM cart_items WHERE user_id=? AND product_id=? AND COALESCE(design_key,'') = ?",
            (user_id, product_id, design_key or ""),
        ).fetchone()
        if row:
            conn.execute("UPDATE cart_items SET quantity = quantity + ?, request_id = COALESCE(?, request_id)"
                         " WHERE id = ?", (quantity, request_id, row["id"]))
        else:
            conn.execute("INSERT INTO cart_items (user_id, product_id, quantity, request_id, design_key)"
                         " VALUES (?,?,?,?,?)", (user_id, product_id, quantity, request_id, design_key))


def get_cart(user_id: int) -> list[dict[str, Any]]:
    return query_all(
        "SELECT c.id, c.product_id, c.quantity, c.request_id, c.design_key, p.name, p.price, p.image_path,"
        " p.in_stock, t.name AS design_name FROM cart_items c JOIN products p ON p.id = c.product_id"
        " LEFT JOIN design_templates t ON t.key = c.design_key WHERE c.user_id = ? ORDER BY c.id",
        (user_id,),
    )


def update_quantity(cart_item_id: int, user_id: int, quantity: int) -> None:
    if quantity < 1:
        remove_item(cart_item_id, user_id)
    else:
        execute("UPDATE cart_items SET quantity=? WHERE id=? AND user_id=?", (quantity, cart_item_id, user_id))


def remove_item(cart_item_id: int, user_id: int) -> None:
    execute("DELETE FROM cart_items WHERE id=? AND user_id=?", (cart_item_id, user_id))


def cart_total(items: list[dict[str, Any]]) -> float:
    return float(sum(i["price"] * i["quantity"] for i in items))


def place_order(user_id: int, address: str, phone: str, payment_method: str) -> tuple[int | None, str | None]:
    address, phone = (address or "").strip(), (phone or "").strip()
    if len(address) < 8:
        return None, "Please enter a complete delivery address."
    if len("".join(ch for ch in phone if ch.isdigit())) < 10:
        return None, "Please enter a valid phone number."
    if payment_method not in PAYMENT_METHODS:
        return None, "Select a payment method."
    items = get_cart(user_id)
    if not items:
        return None, "Your cart is empty."
    unavailable = [i["name"] for i in items if not i["in_stock"]]
    if unavailable:
        return None, "Out of stock: " + ", ".join(unavailable)

    with get_conn() as conn:
        order_id = conn.execute(
            "INSERT INTO orders (user_id, total, address, phone, payment_method) VALUES (?,?,?,?,?)",
            (user_id, cart_total(items), address, phone, payment_method),
        ).lastrowid
        for i in items:
            conn.execute(
                "INSERT INTO order_items (order_id, product_id, product_name, unit_price, quantity,"
                " request_id, design_key) VALUES (?,?,?,?,?,?,?)",
                (order_id, i["product_id"], i["name"], i["price"], i["quantity"], i["request_id"], i["design_key"]),
            )
        conn.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
    return int(order_id), None


def list_orders(user_id: int | None = None) -> list[dict[str, Any]]:
    sql = ("SELECT o.*, u.name AS customer FROM orders o JOIN users u ON u.id = o.user_id")
    params: tuple = ()
    if user_id is not None:
        sql += " WHERE o.user_id = ?"
        params = (user_id,)
    return query_all(sql + " ORDER BY o.id DESC", params)


def order_items(order_id: int) -> list[dict[str, Any]]:
    return query_all("SELECT oi.*, t.name AS design_name FROM order_items oi"
                     " LEFT JOIN design_templates t ON t.key = oi.design_key WHERE oi.order_id = ?", (order_id,))


def set_order_status(order_id: int, status: str) -> None:
    if status in ORDER_STATUSES:
        execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))


def sales_summary() -> dict[str, Any]:
    row = query_one("SELECT COUNT(*) AS orders, COALESCE(SUM(total),0) AS revenue FROM orders WHERE status != 'Cancelled'")
    return row or {"orders": 0, "revenue": 0}
