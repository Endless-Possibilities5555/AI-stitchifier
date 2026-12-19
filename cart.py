"""Cart and checkout."""
from __future__ import annotations

import streamlit as st

from core import orders
from core import visualizations as viz
from ui import state
from ui.components import money, show_image


def render() -> None:
    st.header("🛒 Your Cart")
    if not state.require_login("Log in to view your cart."):
        return
    user = state.current_user()
    items = orders.get_cart(user["id"])
    if not items:
        st.info("Your cart is empty.")
        if st.button("Browse the collection", key="cart_browse"):
            state.goto("Shop")
            st.rerun()
        return

    for item in items:
        with st.container(border=True):
            c_img, c_info, c_qty, c_rm = st.columns([1, 3, 1, 1])
            with c_img:
                show_image(item["image_path"])
            with c_info:
                st.markdown(f"**{item['name']}** — unstitched fabric")
                st.write(f"{money(item['price'])} each")
                if item["design_name"]:
                    st.caption(f"Visualization reference: {item['design_name']} (preview only)")
            with c_qty:
                qty = st.number_input("Qty", 1, 20, int(item["quantity"]), key=f"qty_{item['id']}")
                if qty != item["quantity"]:
                    orders.update_quantity(item["id"], user["id"], int(qty))
                    st.rerun()
            with c_rm:
                if st.button("Remove", key=f"rm_{item['id']}"):
                    orders.remove_item(item["id"], user["id"])
                    st.rerun()
            if item["request_id"] and item["design_key"]:
                finals = viz.get_images(item["request_id"], "final", item["design_key"])
                if finals:
                    with st.expander("View saved visualization"):
                        show_image(finals[-1]["path"])

    st.subheader(f"Total: {money(orders.cart_total(items))}")
    st.markdown("#### Delivery & payment")
    with st.form("checkout_form"):
        address = st.text_area("Delivery address")
        phone = st.text_input("Phone number")
        method = st.selectbox("Payment method", orders.PAYMENT_METHODS)
        placed = st.form_submit_button("Place order", type="primary")
    if placed:
        order_id, error = orders.place_order(user["id"], address, phone, method)
        if error:
            st.error(error)
        else:
            st.success(f"Order #{order_id} placed. Thank you!")
            st.balloons()
