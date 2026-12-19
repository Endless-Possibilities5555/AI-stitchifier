"""AI Dress Studio - Streamlit entry point.  Run with:  streamlit run app.py"""
from __future__ import annotations

import streamlit as st

from config import get_settings
from core import database

st.set_page_config(page_title="AI Dress Studio", page_icon="👗", layout="wide")


@st.cache_resource(show_spinner=False)
def _bootstrap() -> bool:
    database.init_db()
    return True


def _sidebar() -> str:
    from ui import state

    settings = get_settings()
    user = state.current_user()
    pages = ["Shop", "Cart", "My Account"] if user else ["Shop", "Login / Register"]
    if state.is_admin():
        pages.append("Admin")

    pending = st.session_state.pop("_goto", None)
    if pending in pages:
        st.session_state["page"] = pending
    if st.session_state.get("page") not in pages:
        st.session_state["page"] = pages[0]

    with st.sidebar:
        st.title(f"👗 {settings.app_name}")
        if user:
            st.write(f"Hello, **{user['name']}**")
            if st.button("Log out", key="logout_btn"):
                state.logout()
                st.rerun()
        st.radio("Navigate", pages, key="page")
        st.divider()
        st.caption("Fabric analysis: " + ("Groq vision ✅" if settings.groq_enabled else "offline (no GROQ_API_KEY)"))
    return st.session_state["page"]


def main() -> None:
    _bootstrap()
    from ui import account, admin, auth_page, cart, shop, state

    state.init()
    page = _sidebar()
    {
        "Shop": shop.render,
        "Cart": cart.render,
        "My Account": account.render,
        "Login / Register": auth_page.render,
        "Admin": admin.render,
    }[page]()


main()
