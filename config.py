"""Central configuration for AI Dress Studio.

Values are read (in order) from environment variables / a local ``.env`` file,
then from Streamlit secrets (used on Streamlit Community Cloud), then defaults.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _read(name: str, default: str = "") -> str:
    """Read a setting from env vars, then Streamlit secrets, then default."""
    value = os.getenv(name)
    if value and value.strip():
        return value.strip()
    try:  # Streamlit may be missing (tests) or have no secrets file.
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:  # noqa: BLE001 - any failure simply means "not set"
        pass
    return default


def _read_int(name: str, default: int) -> int:
    try:
        return int(_read(name, str(default)))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    app_name: str
    currency: str
    # Groq (vision model used for fabric analysis)
    groq_api_key: str
    groq_vision_models: tuple[str, ...]
    groq_timeout: int
    # Optional free image-generation providers
    image_provider: str  # "none" | "huggingface" | "pollinations"
    hf_token: str
    hf_model_url: str
    pollinations_key: str
    # Cost control
    max_requests_per_day: int
    max_ai_renders_per_day: int
    # Storage / bootstrap admin
    data_dir: Path
    admin_email: str
    admin_password: str

    @property
    def db_path(self) -> Path:
        return self.data_dir / "ai_dress_studio.db"

    @property
    def groq_enabled(self) -> bool:
        return bool(self.groq_api_key)

    def ensure_dirs(self) -> None:
        for sub in ("", "uploads", "generated"):
            (self.data_dir / sub).mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    models: list[str] = []
    primary = _read("GROQ_VISION_MODEL")
    if primary:
        models.append(primary)
    for name in _read("GROQ_VISION_FALLBACKS", "qwen/qwen3.8-27b,qwen/qwen3.6-27b").split(","):
        name = name.strip()
        if name and name not in models:
            models.append(name)

    data_dir = Path(_read("DATA_DIR", str(BASE_DIR / "data"))).expanduser()
    if not data_dir.is_absolute():
        data_dir = BASE_DIR / data_dir

    settings = Settings(
        app_name=_read("APP_NAME", "AI Dress Studio"),
        currency=_read("CURRENCY", "Rs."),
        groq_api_key=_read("GROQ_API_KEY"),
        groq_vision_models=tuple(models),
        groq_timeout=_read_int("GROQ_TIMEOUT", 60),
        image_provider=_read("IMAGE_PROVIDER", "none").lower(),
        hf_token=_read("HF_TOKEN"),
        hf_model_url=_read(
            "HF_MODEL_URL",
            "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell",
        ),
        pollinations_key=_read("POLLINATIONS_API_KEY"),
        max_requests_per_day=_read_int("MAX_REQUESTS_PER_DAY", 20),
        max_ai_renders_per_day=_read_int("MAX_AI_RENDERS_PER_DAY", 10),
        data_dir=data_dir,
        admin_email=_read("ADMIN_EMAIL", "admin@example.com").lower(),
        admin_password=_read("ADMIN_PASSWORD", "admin123"),
    )
    settings.ensure_dirs()
    return settings
