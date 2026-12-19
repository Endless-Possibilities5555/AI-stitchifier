"""Session-state helpers shared by all pages."""
from __future__ import annotations

from typing import Any

import streamlit as st

_FACTORIES = {
    "user": lambda: None,
    "page": lambda: "Shop",
    "shop_view": lambda: "list",      # list | detail | studio
    "product_id": lambda: None,
    "studio": dict,                    # {product_id: {"batch","selected","finals","errors"}}
}


def init() -> None:
    for key, factory in _FACTORIES.items():
        if key not in st.session_state:
            st.session_state[key] = factory()


def current_user() -> dict[str, Any] | None:
    return st.session_state.get("user")


def is_admin() -> bool:
    user = current_user()
    return bool(user and user.get("role") == "admin")


def login(user: dict[str, Any]) -> None:
    st.session_state["user"] = user
    st.session_state["studio"] = {}


def logout() -> None:
    for key, factory in _FACTORIES.items():
        st.session_state[key] = factory()


def goto(page: str) -> None:
    """Request navigation; applied before the sidebar radio is created."""
    st.session_state["_goto"] = page


def open_product(product_id: int, view: str = "detail") -> None:
    st.session_state["product_id"] = product_id
    st.session_state["shop_view"] = view
    st.session_state["_goto"] = "Shop"


def require_login(message: str = "Please log in to continue.") -> bool:
    if current_user():
        return True
    st.warning(message)
    if st.button("Go to Login / Register", key="require_login_btn"):
        goto("Login / Register")
        st.rerun()
    return False
