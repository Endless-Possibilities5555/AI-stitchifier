"""Groq vision client (OpenAI-compatible REST API) used for fabric analysis.

Groq has no image-*generation* models; its vision LLMs *understand* the fabric
(colours, print, embroidery) and write styling advice for each design.
"""
from __future__ import annotations

import base64
import io
import json
import re
from typing import Any

import requests
from PIL import Image

API_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqError(RuntimeError):
    """Any Groq failure (network, rate limit, bad model, bad answer)."""


class GroqAuthError(GroqError):
    """Invalid/missing API key - no point trying other models."""


def image_to_data_url(img: Image.Image, max_side: int = 896) -> str:
    img = img.convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def extract_json(text: str) -> dict[str, Any]:
    """Parse the first JSON object in a model reply (tolerates <think> and ``` fences)."""
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise GroqError("The model did not return JSON.")
    try:
        data = json.loads(text[start: end + 1])
    except json.JSONDecodeError as exc:
        raise GroqError(f"Could not parse the model's JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise GroqError("Unexpected JSON shape.")
    return data


def build_prompt(templates: list[dict]) -> str:
    designs = "\n".join(f'- "{t["key"]}": {t["name"]} ({t["description"]})' for t in templates)
    keys = ", ".join(f'"{t["key"]}"' for t in templates)
    return (
        "You are a textile expert for Pakistani unstitched women's suits. Look at this fabric image and "
        "describe the FABRIC ONLY (ignore any model or background).\n"
        "Reply with ONE JSON object and nothing else, using exactly these keys:\n"
        '{"fabric_type": "lawn|cotton|chiffon|silk|linen|other",'
        ' "dominant_colors": ["#rrggbb", ...up to 4, most common first],'
        ' "color_names": ["plain english names matching dominant_colors"],'
        ' "pattern": "plain|floral|geometric|striped|paisley|abstract|embroidered|other",'
        ' "pattern_description": "max 30 words: motifs, their colours, size and density",'
        ' "embroidery": "none, or a short description",'
        ' "summary": "one sentence",'
        f' "recommendations": {{ {keys} : one short sentence each on how well this design suits the fabric }} }}\n'
        f"Stitching designs:\n{designs}"
    )


class GroqVisionClient:
    def __init__(self, api_key: str, models: tuple[str, ...] | list[str], timeout: int = 60) -> None:
        self.api_key = api_key
        self.models = list(models)
        self.timeout = timeout

    def _chat(self, model: str, prompt: str, data_url: str) -> str:
        payload = {
            "model": model,
            "temperature": 0.2,
            "max_tokens": 1800,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }],
        }
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        try:
            resp = requests.post(API_URL, headers=headers, json=payload, timeout=self.timeout)
        except requests.RequestException as exc:
            raise GroqError(f"network error ({exc.__class__.__name__})") from exc

        if resp.status_code == 401:
            raise GroqAuthError("Invalid Groq API key.")
        if resp.status_code == 429:
            raise GroqError("rate limit reached - try again in a minute")
        if resp.status_code != 200:
            try:
                detail = resp.json()["error"]["message"]
            except Exception:  # noqa: BLE001
                detail = resp.text[:200]
            raise GroqError(f"HTTP {resp.status_code}: {detail}")
        try:
            return resp.json()["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, ValueError) as exc:
            raise GroqError("unexpected response format") from exc

    def analyze_fabric(self, img: Image.Image, templates: list[dict]) -> tuple[dict[str, Any], str]:
        """Return (parsed_json, model_used). Tries each configured model in order."""
        if not self.api_key:
            raise GroqAuthError("GROQ_API_KEY is not set.")
        prompt, data_url, errors = build_prompt(templates), image_to_data_url(img), []
        for model in self.models:
            try:
                return extract_json(self._chat(model, prompt, data_url)), model
            except GroqAuthError:
                raise
            except GroqError as exc:
                errors.append(f"{model}: {exc}")
        raise GroqError("; ".join(errors) or "No Groq vision model configured.")
