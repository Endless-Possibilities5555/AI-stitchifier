"""Administrator dashboard."""
from __future__ import annotations

import streamlit as st

from ai.silhouette import STYLES
from core import auth, catalog, orders, storage
from core import visualizations as viz
from ui import state
from ui.components import money, show_image


def _options(base: list[str], current: str) -> list[str]:
    return base if current in base else [*base, current]


def render() -> None:
    st.header("🛠 Admin Dashboard")
    if not state.is_admin():
        st.error("Administrator access required.")
        return
    tabs = st.tabs(["Products", "Design templates", "AI requests", "Orders", "Customers", "Analytics"])
    with tabs[0]:
        _products()
    with tabs[1]:
        _templates()
    with tabs[2]:
        rows = viz.admin_requests()
        if rows:
            st.dataframe(rows)
        else:
            st.info("No AI requests yet.")
    with tabs[3]:
        _orders()
    with tabs[4]:
        st.dataframe(auth.list_users())
    with tabs[5]:
        _analytics()


# ----------------------------------------------------------------- products
def _read_uploads(main_file, close_file) -> tuple[dict, str | None]:
    """Store uploaded images; return ({paths}, error)."""
    paths: dict = {}
    try:
        if main_file is not None:
            paths["image_path"] = storage.save_upload(main_file.getvalue())
        if close_file is not None:
            paths["fabric_image_path"] = storage.save_upload(close_file.getvalue())
    except ValueError as exc:
        return {}, str(exc)
    return paths, None


def _product_fields(prefix: str, p: dict | None) -> dict:
    p = p or {}
    c1, c2 = st.columns(2)
    name = c1.text_input("Product name", p.get("name", ""), key=f"{prefix}_name")
    price = c2.number_input("Price", min_value=0.0, value=float(p.get("price", 5000.0)), step=100.0, key=f"{prefix}_price")
    fabrics = _options(catalog.FABRIC_TYPES, p.get("fabric_type", "Lawn"))
    patterns = _options(catalog.PATTERNS, p.get("pattern", "Printed"))
    fabric = c1.selectbox("Fabric type", fabrics, index=fabrics.index(p.get("fabric_type", "Lawn")), key=f"{prefix}_fabric")
    pattern = c2.selectbox("Pattern", patterns, index=patterns.index(p.get("pattern", "Printed")), key=f"{prefix}_pattern")
    color = c1.text_input("Primary colour", p.get("color", ""), key=f"{prefix}_color")
    pieces = c2.text_input("Pieces", p.get("pieces", "Shirt, Trouser, Dupatta"), key=f"{prefix}_pieces")
    description = st.text_area("Description", p.get("description", ""), key=f"{prefix}_desc")
    in_stock = st.checkbox("In stock", bool(p.get("in_stock", 1)), key=f"{prefix}_stock")
    return {"name": name, "price": price, "fabric_type": fabric, "pattern": pattern, "color": color,
            "pieces": pieces, "description": description, "in_stock": in_stock}


def _products() -> None:
    with st.expander("➕ Add a new product", expanded=False):
        with st.form("add_product_form"):
            data = _product_fields("new", None)
            main = st.file_uploader("Main product image (required)", type=["jpg", "jpeg", "png", "webp"], key="new_main")
            close = st.file_uploader("Fabric close-up used by the AI (optional, recommended)",
                                     type=["jpg", "jpeg", "png", "webp"], key="new_close")
            submitted = st.form_submit_button("Add product", type="primary")
        if submitted:
            if not data["name"].strip():
                st.error("Product name is required.")
            elif main is None:
                st.error("Please upload a main product image.")
            else:
                paths, error = _read_uploads(main, close)
                if error:
                    st.error(error)
                else:
                    catalog.add_product({**data, **paths})
                    st.success("Product added.")

    st.subheader("Existing products")
    for p in catalog.list_products():
        with st.expander(f"#{p['id']} — {p['name']} ({money(p['price'])})"):
            show_image(p["image_path"])
            with st.form(f"edit_product_{p['id']}"):
                data = _product_fields(f"edit{p['id']}", p)
                main = st.file_uploader("Replace main image", type=["jpg", "jpeg", "png", "webp"], key=f"edit{p['id']}_main")
                close = st.file_uploader("Replace fabric close-up", type=["jpg", "jpeg", "png", "webp"], key=f"edit{p['id']}_close")
                save = st.form_submit_button("Save changes", type="primary")
                delete = st.form_submit_button("Delete product")
            if save:
                paths, error = _read_uploads(main, close)
                if error:
                    st.error(error)
                else:
                    if "image_path" in paths and "fabric_image_path" not in paths and p["fabric_image_path"] == p["image_path"]:
                        paths["fabric_image_path"] = paths["image_path"]  # keep AI image in sync
                    catalog.update_product(p["id"], {**data, "in_stock": int(data["in_stock"]), **paths})
                    st.success("Saved. Reload the list to see changes.")
            if delete:
                catalog.delete_product(p["id"])
                st.warning("Product deleted. Reload the list to update it.")


# ---------------------------------------------------------------- templates
def _templates() -> None:
    st.caption("The first enabled templates (by sort order) are the designs shown to customers. "
               "The *style* picks the silhouette used by the fabric renderer.")
    styles = list(STYLES)
    for t in catalog.list_templates(enabled_only=False):
        with st.expander(f"{t['name']} ({'enabled' if t['enabled'] else 'disabled'})"):
            with st.form(f"tpl_{t['id']}"):
                name = st.text_input("Name", t["name"], key=f"tpl_name_{t['id']}")
                desc = st.text_input("Description", t["description"], key=f"tpl_desc_{t['id']}")
                hint = st.text_input("AI prompt hint", t["prompt_hint"], key=f"tpl_hint_{t['id']}")
                opts = _options(styles, t["style"])
                style = st.selectbox("Silhouette style", opts, index=opts.index(t["style"]), key=f"tpl_style_{t['id']}")
                order = st.number_input("Sort order", value=int(t["sort_order"]), step=1, key=f"tpl_order_{t['id']}")
                enabled = st.checkbox("Enabled", bool(t["enabled"]), key=f"tpl_en_{t['id']}")
                if st.form_submit_button("Save template"):
                    if not name.strip():
                        st.error("Name is required.")
                    else:
                        catalog.save_template(t["id"], {"name": name, "description": desc, "prompt_hint": hint,
                                                        "style": style, "enabled": enabled, "sort_order": order})
                        st.success("Saved.")
    with st.expander("➕ Add template"):
        with st.form("tpl_new"):
            name = st.text_input("Name", key="tpl_new_name")
            desc = st.text_input("Description", key="tpl_new_desc")
            hint = st.text_input("AI prompt hint", key="tpl_new_hint")
            style = st.selectbox("Silhouette style", styles, key="tpl_new_style")
            if st.form_submit_button("Add template"):
                if not name.strip():
                    st.error("Name is required.")
                else:
                    catalog.save_template(None, {"name": name, "description": desc, "prompt_hint": hint,
                                                 "style": style, "enabled": True, "sort_order": 99})
                    st.success("Template added.")


# ------------------------------------------------------------------- orders
def _orders() -> None:
    all_orders = orders.list_orders()
    if not all_orders:
        st.info("No orders yet.")
    for o in all_orders:
        with st.expander(f"Order #{o['id']} — {o['customer']} — {money(o['total'])} — {o['status']}"):
            for it in orders.order_items(o["id"]):
                extra = f" (design ref: {it['design_name']})" if it["design_name"] else ""
                st.write(f"{it['quantity']} × {it['product_name']}{extra}")
            st.caption(f"{o['address']} • {o['phone']} • {o['payment_method']}")
            current = o["status"] if o["status"] in orders.ORDER_STATUSES else orders.ORDER_STATUSES[0]
            status = st.selectbox("Status", orders.ORDER_STATUSES, index=orders.ORDER_STATUSES.index(current),
                                  key=f"status_{o['id']}")
            if st.button("Update status", key=f"status_btn_{o['id']}"):
                orders.set_order_status(o["id"], status)
                st.success("Status updated.")


# ---------------------------------------------------------------- analytics
def _analytics() -> None:
    sales, ai = orders.sales_summary(), viz.analytics()
    c1, c2, c3 = st.columns(3)
    c1.metric("Orders", int(sales["orders"]))
    c2.metric("Revenue", money(sales["revenue"]))
    c3.metric("AI requests", ai["total"])
    c4, c5, c6 = st.columns(3)
    c4.metric("AI generation success rate", f"{ai['success_rate']:.0f}%")
    c5.metric("Design selection rate", f"{ai['selection_rate']:.0f}%")
    c6.metric("Avg. preview time", f"{ai['avg_seconds']:.1f}s")
    st.metric("Ordered items with a visualization reference", ai["ordered_with_visualization"])
