"""Login / Register page."""
from __future__ import annotations

import streamlit as st

from core import auth
from ui import state


def render() -> None:
    st.header("Welcome")
    login_tab, register_tab = st.tabs(["Log in", "Create account"])

    with login_tab:
        with st.form("login_form"):
            identifier = st.text_input("Email or phone number")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Log in")
        if submitted:
            user, error = auth.login(identifier, password)
            if error:
                st.error(error)
            else:
                state.login(user)
                state.goto("Shop")
                st.rerun()

    with register_tab:
        with st.form("register_form"):
            name = st.text_input("Full name")
            identifier = st.text_input("Email or phone number", key="reg_identifier")
            password = st.text_input("Password (min 6 characters)", type="password", key="reg_password")
            submitted = st.form_submit_button("Create account")
        if submitted:
            user, error = auth.register(name, identifier, password)
            if error:
                st.error(error)
            else:
                state.login(user)
                state.goto("Shop")
                st.rerun()
