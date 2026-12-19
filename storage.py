"""Image file storage helpers (uploads and generated images)."""
from __future__ import annotations

import io
import uuid
from pathlib import Path

from PIL import Image, ImageOps

from config import get_settings

MAX_UPLOAD_BYTES = 8 * 1024 * 1024


def save_upload(data: bytes, max_side: int = 1600) -> str:
    """Validate and store an uploaded image; return a data-dir-relative path."""
    if not data:
        raise ValueError("The uploaded file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Image is larger than 8 MB.")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:  # noqa: BLE001
        raise ValueError("The file is not a valid image.") from exc
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((max_side, max_side))
    return save_image(img, "uploads")


def save_image(img: Image.Image, subdir: str = "generated", quality: int = 92) -> str:
    """Save a PIL image as JPEG and return its relative path."""
    rel = f"{subdir}/{uuid.uuid4().hex}.jpg"
    path = get_settings().data_dir / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, "JPEG", quality=quality)
    return rel


def resolve(rel: str) -> Path:
    """Turn a stored relative path into an absolute one (no path traversal)."""
    root = get_settings().data_dir.resolve()
    path = (root / rel).resolve()
    if root not in path.parents and path != root:
        raise ValueError("Invalid file path.")
    return path


def load_image(rel: str) -> Image.Image:
    with Image.open(resolve(rel)) as img:
        return img.convert("RGB")


def exists(rel: str | None) -> bool:
    if not rel:
        return False
    try:
        return resolve(rel).is_file()
    except ValueError:
        return False
