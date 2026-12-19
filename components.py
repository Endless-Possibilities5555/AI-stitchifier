"""Small reusable UI pieces."""
from __future__ import annotations

import streamlit as st

from ai.fabric import FabricAnalysis, is_hex
from config import get_settings
from core import storage

DISCLAIMER = (
    "AI-generated design preview, for illustration only. You are buying the original **unstitched fabric**; "
    "actual stitching, fit and drape may differ."
)


def money(value: float) -> str:
    return f"{get_settings().currency} {value:,.0f}"


def show_image(rel: str | None, caption: str | None = None) -> None:
    if rel and storage.exists(rel):
        st.image(str(storage.resolve(rel)), caption=caption)
    else:
        st.caption("Image not available.")


def swatches(analysis: FabricAnalysis) -> None:
    chips = []
    for i, color in enumerate(analysis.palette[:5]):
        if is_hex(color):
            name = analysis.color_names[i] if i < len(analysis.color_names) else color
            chips.append(
                f'<span style="display:inline-block;width:22px;height:22px;border-radius:50%;'
                f'background:{color};border:1px solid #888;margin-right:6px;vertical-align:middle" '
                f'title="{name}"></span>'
            )
    if chips:
        st.markdown("".join(chips), unsafe_allow_html=True)
