"""AI Dress Studio: generate five designs, select one, view the final preview."""
from __future__ import annotations

import streamlit as st

from ai import pipeline
from ai.generators import get_generator
from config import get_settings
from core import orders
from ui import state
from ui.components import DISCLAIMER, money, show_image, swatches

TROUSER_LABELS = {"plain": "Plain, matching the main colour", "fabric": "Same print as the shirt"}


def _studio_state(product_id: int) -> dict | None:
    return st.session_state["studio"].get(product_id)


def render(product: dict) -> None:
    settings = get_settings()
    user = state.current_user()

    if st.button("← Back to product", key="studio_back"):
        st.session_state["shop_view"] = "detail"
        st.rerun()
    st.header("👗 AI Dress Studio")
    st.caption(f"Selected product: **{product['name']}** — {money(product['price'])}")
    if not state.require_login("Log in to generate AI visualizations."):
        return

    left, right = st.columns([1, 2])
    with left:
        show_image(product.get("fabric_image_path") or product["image_path"], caption="Your fabric")
        trouser_mode = st.radio("Trousers", list(TROUSER_LABELS), format_func=TROUSER_LABELS.get, key="studio_trouser")
        pattern_scale = st.slider("Print size", 0.5, 2.0, 1.0, 0.1, key="studio_scale",
                                  help="Scales the fabric print on the garment.")
        generate = st.button("✨ Generate 5 designs", type="primary", key="studio_generate")
    with right:
        if generate:
            _run_previews(user, product, {"trouser_mode": trouser_mode, "pattern_scale": pattern_scale})
        data = _studio_state(product["id"])
        if not data:
            st.info("Click **Generate 5 designs** to see your fabric stitched in five styles.")
            return
        _show_analysis(data["batch"])

    st.divider()
    _show_designs(product, data)
    if data.get("selected"):
        st.divider()
        _show_final(user, product, data)
    st.caption(DISCLAIMER)


def _run_previews(user: dict, product: dict, options: dict) -> None:
    bar = st.progress(0.0, text="Starting...")

    def cb(fraction: float, message: str) -> None:
        bar.progress(min(max(fraction, 0.0), 1.0), text=message)

    try:
        batch = pipeline.generate_previews(user["id"], product, options, cb)
        st.session_state["studio"][product["id"]] = {"batch": batch, "selected": None, "finals": {}, "errors": {}}
    except pipeline.PipelineError as exc:
        st.error(f"{exc} Your selected product is kept — press Generate to retry.")
    finally:
        bar.empty()


def _show_analysis(batch: pipeline.PreviewBatch) -> None:
    a = batch.analysis
    st.subheader("Fabric analysis")
    swatches(a)
    st.write(a.summary or a.pattern_description)
    bits = [x for x in (a.fabric_type and f"Fabric: {a.fabric_type}", a.pattern and f"Pattern: {a.pattern}",
                        a.embroidery and a.embroidery != "none" and f"Embroidery: {a.embroidery}") if x]
    if bits:
        st.caption(" • ".join(bits))
    st.caption(f"Analysed by: {'Groq (' + a.model + ')' if a.source == 'groq' else 'offline colour analysis'}")
    if a.warning:
        st.warning(a.warning)


def _show_designs(product: dict, data: dict) -> None:
    st.subheader("Choose your stitching design")
    designs = data["batch"].designs
    cols = st.columns(len(designs))
    for col, d in zip(cols, designs):
        with col:
            selected = data["selected"] == d.key
            show_image(d.path)
            st.markdown(f"**{d.name}**")
            st.caption(d.description)
            if st.button("✓ Selected" if selected else "Select", key=f"pick_{d.key}",
                         type="primary" if selected else "secondary"):
                data["selected"] = d.key
                data["errors"].pop(d.key, None)
                st.rerun()


def _show_final(user: dict, product: dict, data: dict) -> None:
    key, batch = data["selected"], data["batch"]
    design = next((d for d in batch.designs if d.key == key), None)
    if design is None:
        return
    st.subheader(f"Your fabric as: {design.name}")

    if key not in data["finals"] and key not in data["errors"]:
        bar = st.progress(0.0, text="Preparing...")
        try:
            data["finals"][key] = pipeline.generate_final(
                user["id"], batch.request_id, key, False,
                lambda f, m: bar.progress(min(max(f, 0.0), 1.0), text=m))
        except pipeline.PipelineError as exc:
            data["errors"][key] = str(exc)
        except Exception as exc:  # noqa: BLE001
            data["errors"][key] = f"Unexpected error ({exc.__class__.__name__})."
        finally:
            bar.empty()
    if key in data["errors"]:
        st.error(data["errors"][key])
        if st.button("Retry", key="final_retry"):
            data["errors"].pop(key, None)
            st.rerun()
        return

    final = data["finals"][key]
    main, side = st.columns([3, 2])
    with main:
        tab_exact, tab_ai = st.tabs(["Exact fabric preview", "AI photo render (experimental)"])
        with tab_exact:
            show_image(final.exact_path)
        with tab_ai:
            _ai_tab(user, batch, key, final, data)
    with side:
        st.metric("Fabric colour match", f"{final.exact_score:.0f}%",
                  help="Colour similarity between your fabric photo and the garment area of the preview.")
        if design.note:
            st.info(f"**AI stylist note:** {design.note}")
        qty = st.number_input("Quantity", 1, 20, 1, key="studio_qty")
        in_stock = bool(product["in_stock"])
        if st.button("Add fabric to cart (with this design)", type="primary", key="studio_add", disabled=not in_stock):
            orders.add_to_cart(user["id"], product["id"], int(qty), batch.request_id, key)
            st.success("Added. The design is saved as a reference; you're buying the unstitched fabric.")
        if st.button("Add fabric to cart (no design)", key="studio_add_plain", disabled=not in_stock):
            orders.add_to_cart(user["id"], product["id"], int(qty))
            st.success("Added to cart.")
        if st.button("Go to cart →", key="studio_to_cart"):
            state.goto("Cart")
            st.rerun()


def _ai_tab(user: dict, batch: pipeline.PreviewBatch, key: str, final: pipeline.FinalResult, data: dict) -> None:
    generator, reason = get_generator(get_settings())
    if final.ai_path:
        show_image(final.ai_path)
        if final.ai_score is not None:
            st.caption(f"Colour match with your fabric: {final.ai_score:.0f}%")
        st.caption("Experimental: AI models imagine the print from a description, so details can differ from "
                   "your real fabric. Trust the exact preview for the print.")
    elif generator is None:
        st.info(reason)
    else:
        st.write(f"Generate a photo-style render using **{generator.name}** and the fabric description from Groq. "
                 "Slower, and the print may not match exactly.")
        if st.button("Generate AI photo render", key="ai_render_btn"):
            with st.spinner("Generating (can take up to a minute)..."):
                try:
                    data["finals"][key] = pipeline.generate_final(user["id"], batch.request_id, key, True)
                except pipeline.PipelineError as exc:
                    st.error(str(exc))
                    return
            for warning in data["finals"][key].warnings:
                st.warning(warning)
            if data["finals"][key].ai_path:
                st.rerun()
