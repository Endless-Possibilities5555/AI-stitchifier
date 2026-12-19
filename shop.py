"""Product browsing and product detail pages."""
from __future__ import annotations

import streamlit as st

from core import catalog, orders
from ui import state, studio
from ui.components import money, show_image


def render() -> None:
    view, pid = st.session_state["shop_view"], st.session_state["product_id"]
    product = catalog.get_product(pid) if pid else None
    if view != "list" and product is None:
        st.session_state["shop_view"] = view = "list"
    if view == "detail":
        _detail(product)
    elif view == "studio":
        studio.render(product)
    else:
        _listing()


def _listing() -> None:
    st.header("Unstitched Collection")
    c1, c2, c3 = st.columns([3, 2, 2])
    search = c1.text_input("Search", key="shop_search", placeholder="e.g. floral, lawn, blue")
    fabric = c2.selectbox("Fabric", ["All"] + catalog.FABRIC_TYPES, key="shop_fabric")
    in_stock = c3.checkbox("In stock only", key="shop_stock")

    products = catalog.list_products(search, fabric, in_stock)
    if not products:
        st.info("No products match your filters.")
        return
    cols = st.columns(3)
    for i, p in enumerate(products):
        with cols[i % 3]:
            with st.container(border=True):
                show_image(p["image_path"])
                st.markdown(f"**{p['name']}**")
                st.caption(f"{p['fabric_type']} • {p['pattern']} • {p['color']}")
                st.write(money(p["price"]) + ("" if p["in_stock"] else "  — *Out of stock*"))
                if st.button("View details", key=f"view_{p['id']}"):
                    state.open_product(p["id"])
                    st.rerun()


def _detail(product: dict) -> None:
    user = state.current_user()
    if st.button("← Back to collection", key="detail_back"):
        st.session_state["shop_view"] = "list"
        st.rerun()

    left, right = st.columns([1, 1])
    with left:
        show_image(product["image_path"])
        if product.get("fabric_image_path") and product["fabric_image_path"] != product["image_path"]:
            show_image(product["fabric_image_path"], caption="Fabric close-up")
    with right:
        st.subheader(product["name"])
        st.markdown(f"### {money(product['price'])}")
        st.write(product["description"] or "No description provided.")
        st.write(f"**Fabric:** {product['fabric_type']}  \n**Pattern:** {product['pattern']}  \n"
                 f"**Colour:** {product['color'] or '—'}  \n**Includes:** {product['pieces']}  \n"
                 f"**Availability:** {'In stock' if product['in_stock'] else 'Out of stock'}")
        st.caption("This is unstitched fabric. Use the AI Dress Studio to preview stitched designs.")

        if st.button("✨ Visualize with AI", type="primary", key="visualize_btn"):
            st.session_state["shop_view"] = "studio"
            st.rerun()

        qty = st.number_input("Quantity", min_value=1, max_value=20, value=1, key="detail_qty")
        b1, b2 = st.columns(2)
        if b1.button("Add to cart", key="detail_add", disabled=not product["in_stock"]):
            if state.require_login("Log in to add items to your cart."):
                orders.add_to_cart(user["id"], product["id"], int(qty))
                st.success("Added to cart.")
        if user:
            is_fav = catalog.is_favorite(user["id"], product["id"])
            if b2.button("♥ Remove favourite" if is_fav else "♡ Save to favourites", key="detail_fav"):
                catalog.toggle_favorite(user["id"], product["id"])
                st.rerun()
