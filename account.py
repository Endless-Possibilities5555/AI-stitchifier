"""Customer account: orders, favourites and saved visualizations."""
from __future__ import annotations

import streamlit as st

from core import catalog, orders
from core import visualizations as viz
from ui import state
from ui.components import money, show_image


def render() -> None:
    st.header("👤 My Account")
    if not state.require_login("Log in to see your account."):
        return
    user = state.current_user()
    st.write(f"**{user['name']}** — {user.get('email') or user.get('phone')}")
    tab_orders, tab_favs, tab_viz = st.tabs(["Orders", "Favourites", "My visualizations"])

    with tab_orders:
        my_orders = orders.list_orders(user["id"])
        if not my_orders:
            st.info("No orders yet.")
        for o in my_orders:
            with st.expander(f"Order #{o['id']} — {o['status']} — {money(o['total'])} — {o['created_at']}"):
                for it in orders.order_items(o["id"]):
                    extra = f" (design ref: {it['design_name']})" if it["design_name"] else ""
                    st.write(f"{it['quantity']} × {it['product_name']} @ {money(it['unit_price'])}{extra}")
                st.caption(f"Deliver to: {o['address']} • Payment: {o['payment_method']}")

    with tab_favs:
        favs = catalog.list_favorites(user["id"])
        if not favs:
            st.info("No favourites saved yet.")
        cols = st.columns(3)
        for i, p in enumerate(favs):
            with cols[i % 3], st.container(border=True):
                show_image(p["image_path"])
                st.markdown(f"**{p['name']}**")
                st.write(money(p["price"]))
                if st.button("Open", key=f"fav_open_{p['id']}"):
                    state.open_product(p["id"])
                    st.rerun()

    with tab_viz:
        history = viz.user_history(user["id"])
        if not history:
            st.info("Generate a visualization in the AI Dress Studio and it will appear here.")
        for r in history:
            title = f"{r['product_name']} — {r['design_name'] or 'no design selected'} ({r['created_at']})"
            with st.expander(title):
                if r["selected_design"]:
                    finals = viz.get_images(r["id"], "final", r["selected_design"])
                    if finals:
                        show_image(finals[-1]["path"])
                        continue
                previews = viz.get_images(r["id"], "preview")
                cols = st.columns(max(len(previews), 1))
                for col, img in zip(cols, previews):
                    with col:
                        show_image(img["path"])
