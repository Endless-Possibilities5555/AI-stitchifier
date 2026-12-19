"""Optional free text-to-image providers (Hugging Face FLUX / Pollinations).

These produce *artistic* photo-style renders from a text description. They
cannot copy an exact print, so the app labels them "experimental" and always
offers the exact-fabric preview alongside.
"""
from __future__ import annotations

import io
import time
from urllib.parse import quote

import requests
from PIL import Image

from config import Settings


class GenerationError(RuntimeError):
    pass


class BaseGenerator:
    name = "base"

    def generate(self, prompt: str, width: int = 768, height: int = 1024, seed: int | None = None) -> Image.Image:
        raise NotImplementedError

    @staticmethod
    def _to_image(resp: requests.Response) -> Image.Image:
        ctype = resp.headers.get("content-type", "")
        if not ctype.startswith("image/"):
            raise GenerationError(f"Provider returned {ctype or 'non-image'}: {resp.text[:160]}")
        try:
            return Image.open(io.BytesIO(resp.content)).convert("RGB")
        except Exception as exc:  # noqa: BLE001
            raise GenerationError("Provider returned an unreadable image.") from exc


class HuggingFaceGenerator(BaseGenerator):
    name = "Hugging Face (FLUX.1-schnell)"

    def __init__(self, token: str, url: str, timeout: int = 120) -> None:
        self.token, self.url, self.timeout = token, url, timeout

    def generate(self, prompt, width=768, height=1024, seed=None):
        payload: dict = {"inputs": prompt[:1500], "parameters": {"width": width, "height": height}}
        if seed is not None:
            payload["parameters"]["seed"] = seed
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "image/png"}
        last = "unknown error"
        for attempt in range(3):
            try:
                resp = requests.post(self.url, headers=headers, json=payload, timeout=self.timeout)
            except requests.RequestException as exc:
                last = f"network error ({exc.__class__.__name__})"
                time.sleep(2 * (attempt + 1))
                continue
            if resp.status_code == 200:
                return self._to_image(resp)
            if resp.status_code in (401, 403):
                raise GenerationError("Hugging Face token rejected (needs 'Inference Providers' permission).")
            if resp.status_code == 429:
                raise GenerationError("Hugging Face free quota/rate limit reached.")
            if resp.status_code == 503:  # model warming up
                last = "model is loading"
                try:
                    wait = float(resp.json().get("estimated_time", 10))
                except Exception:  # noqa: BLE001
                    wait = 10
                time.sleep(min(wait, 20))
                continue
            last = f"HTTP {resp.status_code}: {resp.text[:160]}"
            break
        raise GenerationError(f"Hugging Face generation failed: {last}")


class PollinationsGenerator(BaseGenerator):
    name = "Pollinations (FLUX)"

    def __init__(self, api_key: str = "", timeout: int = 120) -> None:
        self.api_key, self.timeout = api_key, timeout

    def generate(self, prompt, width=768, height=1024, seed=None):
        text = quote(prompt[:900], safe="")
        params: dict = {"width": width, "height": height, "model": "flux", "nologo": "true"}
        if seed is not None:
            params["seed"] = seed
        headers = {}
        if self.api_key:
            url = f"https://gen.pollinations.ai/image/{text}"
            headers["Authorization"] = f"Bearer {self.api_key}"
        else:
            url = f"https://image.pollinations.ai/prompt/{text}"
        last = "unknown error"
        for attempt in range(2):
            try:
                resp = requests.get(url, params=params, headers=headers, timeout=self.timeout)
            except requests.RequestException as exc:
                last = f"network error ({exc.__class__.__name__})"
                time.sleep(2)
                continue
            if resp.status_code == 200:
                return self._to_image(resp)
            if resp.status_code in (401, 403):
                raise GenerationError("Pollinations requires an API key (set POLLINATIONS_API_KEY).")
            if resp.status_code == 429:
                raise GenerationError("Pollinations rate limit reached - try again shortly.")
            last = f"HTTP {resp.status_code}"
            time.sleep(2)
        raise GenerationError(f"Pollinations generation failed: {last}")


def get_generator(settings: Settings) -> tuple[BaseGenerator | None, str]:
    """Return (generator, reason). ``generator`` is None when unavailable."""
    provider = settings.image_provider
    if provider in ("", "none", "off"):
        return None, "Set IMAGE_PROVIDER to 'huggingface' or 'pollinations' to enable AI photo renders."
    if provider == "huggingface":
        if not settings.hf_token:
            return None, "HF_TOKEN is not set."
        return HuggingFaceGenerator(settings.hf_token, settings.hf_model_url), ""
    if provider == "pollinations":
        return PollinationsGenerator(settings.pollinations_key), ""
    return None, f"Unknown IMAGE_PROVIDER '{provider}'."
