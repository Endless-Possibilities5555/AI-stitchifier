"""Orchestrates the two-stage visualization flow described in the PRD.

Stage 1 - ``generate_previews``: analyse the fabric (Groq vision, with an
          offline fallback) and render one quick preview per enabled design.
Stage 2 - ``generate_final``: render the chosen design in higher quality and,
          optionally, request an experimental AI photo render.
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Callable

from ai import silhouette
from ai.fabric import FabricAnalysis, analyze_local, hex_to_rgb, merge_groq
from ai.generators import GenerationError, get_generator
from ai.groq_client import GroqAuthError, GroqError, GroqVisionClient
from config import get_settings
from core import catalog, storage, visualizations as viz

log = logging.getLogger(__name__)
ProgressCB = Callable[[float, str], None]


class PipelineError(RuntimeError):
    """A user-presentable failure (the selected product is never lost)."""


@dataclass
class DesignResult:
    key: str
    name: str
    description: str
    path: str
    match_score: float
    note: str = ""


@dataclass
class PreviewBatch:
    request_id: int
    analysis: FabricAnalysis
    designs: list[DesignResult]
    options: dict


@dataclass
class FinalResult:
    key: str
    exact_path: str
    exact_score: float
    ai_path: str | None = None
    ai_score: float | None = None
    warnings: list[str] = field(default_factory=list)


def _noop(_frac: float, _msg: str) -> None:
    return None


# ----------------------------------------------------------------- analysis
def get_analysis(product: dict, templates: list[dict]) -> FabricAnalysis:
    """Cached fabric analysis (Groq when configured, otherwise local)."""
    settings = get_settings()
    fabric_rel = product.get("fabric_image_path") or product["image_path"]
    key = f"{fabric_rel}|{'groq' if settings.groq_enabled else 'local'}|{','.join(t['key'] for t in templates)}"
    if product.get("analysis_json") and product.get("analysis_key") == key:
        try:
            return FabricAnalysis.from_json(product["analysis_json"])
        except (ValueError, TypeError):
            log.warning("Discarding corrupt cached analysis for product %s", product["id"])

    img = storage.load_image(fabric_rel)
    analysis = analyze_local(img)
    if not settings.groq_enabled:
        analysis.warning = "GROQ_API_KEY not set - using offline colour analysis only."
        catalog.save_analysis(product["id"], analysis.to_json(), key)
        return analysis
    try:
        client = GroqVisionClient(settings.groq_api_key, settings.groq_vision_models, settings.groq_timeout)
        data, model = client.analyze_fabric(img, templates)
        analysis = merge_groq(analysis, data, model)
        catalog.save_analysis(product["id"], analysis.to_json(), key)  # cache successes only
    except GroqAuthError as exc:
        analysis.warning = f"Groq: {exc} Using offline analysis."
    except GroqError as exc:
        analysis.warning = f"Groq analysis unavailable ({exc}). Using offline analysis."
    return analysis


def _trouser_rgb(analysis: FabricAnalysis) -> tuple[int, int, int]:
    return hex_to_rgb(analysis.dominant_color)


def build_ai_prompt(template: dict, analysis: FabricAnalysis) -> str:
    colors = ", ".join(dict.fromkeys(analysis.color_names[:4])) or "as in the reference"
    return (
        "Professional full-length fashion catalogue photo of a Pakistani woman model standing straight, "
        "front view, plain light studio background, wearing a stitched "
        f"{template['name']} outfit ({template['prompt_hint']}). The fabric is "
        f"{analysis.fabric_type or 'lawn'} with this exact print: "
        f"{analysis.pattern_description or analysis.pattern or 'printed'}. "
        f"Fabric colours: {colors}. The print and colours must cover the whole outfit consistently. "
        "Sharp focus, realistic textile detail."
    )


# --------------------------------------------------------------- stage 1
def generate_previews(user_id: int, product: dict, options: dict | None = None,
                      progress: ProgressCB = _noop) -> PreviewBatch:
    settings = get_settings()
    options = {"trouser_mode": "plain", "pattern_scale": 1.0, **(options or {})}
    if viz.count_requests_today(user_id) >= settings.max_requests_per_day:
        raise PipelineError(f"Daily limit of {settings.max_requests_per_day} visualizations reached. Try again tomorrow.")
    templates = catalog.list_templates(enabled_only=True)
    if not templates:
        raise PipelineError("No design templates are enabled. Ask the administrator to enable some.")

    request_id = viz.create_request(user_id, product["id"], options)
    started = time.time()
    try:
        progress(0.05, "Analysing your fabric...")
        analysis = get_analysis(product, templates)
        fabric = storage.load_image(product.get("fabric_image_path") or product["image_path"])

        designs: list[DesignResult] = []
        for i, t in enumerate(templates):
            progress(0.15 + 0.8 * i / len(templates), f"Stitching preview {i + 1} of {len(templates)}: {t['name']}")
            img = silhouette.render_design(fabric, t["style"], _trouser_rgb(analysis), options["trouser_mode"],
                                           float(options["pattern_scale"]), supersample=1)
            score = silhouette.fabric_match_score(fabric, img)
            path = storage.save_image(img, "generated")
            viz.add_image(request_id, t["key"], "preview", path, score)
            designs.append(DesignResult(t["key"], t["name"], t["description"], path, score,
                                        analysis.recommendations.get(t["key"], "")))
        viz.complete_request(request_id, analysis.to_json(), int((time.time() - started) * 1000))
        progress(1.0, "Done")
        return PreviewBatch(request_id, analysis, designs, options)
    except PipelineError:
        raise
    except Exception as exc:  # noqa: BLE001 - recorded, then shown to the user
        log.exception("Preview generation failed")
        viz.fail_request(request_id, str(exc), int((time.time() - started) * 1000))
        raise PipelineError(f"Generation failed ({exc.__class__.__name__}). Please retry.") from exc


# --------------------------------------------------------------- stage 2
def generate_final(user_id: int, request_id: int, design_key: str, use_ai_render: bool = False,
                   progress: ProgressCB = _noop) -> FinalResult:
    settings = get_settings()
    req = viz.get_request(request_id)
    if not req or req["user_id"] != user_id or req["status"] != "completed":
        raise PipelineError("This visualization request is not available. Please generate designs again.")
    product = catalog.get_product(req["product_id"])
    template = next((t for t in catalog.list_templates(enabled_only=False) if t["key"] == design_key), None)
    if not product or not template:
        raise PipelineError("The product or design no longer exists.")

    options = json.loads(req["options_json"] or "{}")
    analysis = FabricAnalysis.from_json(req["analysis_json"]) if req["analysis_json"] else analyze_local(
        storage.load_image(product["image_path"]))
    viz.set_selected(request_id, design_key)

    existing_final = viz.get_images(request_id, "final", design_key)
    existing_ai = viz.get_images(request_id, "ai_render", design_key)
    warnings: list[str] = []

    if existing_final and storage.exists(existing_final[-1]["path"]):
        result = FinalResult(design_key, existing_final[-1]["path"], existing_final[-1]["match_score"] or 0.0)
        progress(0.6, "Loaded saved visualization")
    else:
        progress(0.1, "Rendering high-detail visualization...")
        fabric = storage.load_image(product.get("fabric_image_path") or product["image_path"])
        img = silhouette.render_design(fabric, template["style"], _trouser_rgb(analysis),
                                       options.get("trouser_mode", "plain"),
                                       float(options.get("pattern_scale", 1.0)), supersample=2)
        score = silhouette.fabric_match_score(fabric, img)
        path = storage.save_image(img, "generated", quality=95)
        viz.add_image(request_id, design_key, "final", path, score)
        result = FinalResult(design_key, path, score)
        progress(0.6, "Exact-fabric visualization ready")

    if existing_ai and storage.exists(existing_ai[-1]["path"]):
        result.ai_path, result.ai_score = existing_ai[-1]["path"], existing_ai[-1]["match_score"]
    elif use_ai_render:
        generator, reason = get_generator(settings)
        if generator is None:
            warnings.append(f"AI photo render skipped: {reason}")
        elif viz.count_ai_renders_today(user_id) >= settings.max_ai_renders_per_day:
            warnings.append(f"Daily AI photo-render limit ({settings.max_ai_renders_per_day}) reached.")
        else:
            progress(0.7, f"Requesting AI photo render from {generator.name}...")
            try:
                ai_img = generator.generate(build_ai_prompt(template, analysis), seed=request_id * 100 + template["id"])
                fabric = storage.load_image(product.get("fabric_image_path") or product["image_path"])
                result.ai_score = silhouette.fabric_match_score(fabric, ai_img)
                result.ai_path = storage.save_image(ai_img, "generated", quality=92)
                viz.add_image(request_id, design_key, "ai_render", result.ai_path, result.ai_score)
            except GenerationError as exc:
                warnings.append(str(exc))
    result.warnings = warnings
    progress(1.0, "Done")
    return result
