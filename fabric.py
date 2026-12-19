"""Fabric analysis data model + a local (offline) colour/pattern analyser."""
from __future__ import annotations

import colorsys
import json
import re
from dataclasses import asdict, dataclass, field

from PIL import Image, ImageFilter, ImageStat

_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*[max(0, min(255, int(c))) for c in rgb])


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def is_hex(value: object) -> bool:
    return isinstance(value, str) and bool(_HEX_RE.match(value))


def color_name(rgb: tuple[int, int, int]) -> str:
    """Rough human-readable colour name (used for prompts and UI chips)."""
    h, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    if v < 0.18:
        return "black"
    if s < 0.12:
        if v > 0.85:
            return "white" if s < 0.05 else "ivory"
        return "light grey" if v > 0.6 else "grey"
    if v > 0.85 and s < 0.28:
        return "cream"
    hue = h * 360
    for limit, name in [(15, "red"), (40, "orange"), (65, "yellow"), (95, "lime green"), (165, "green"),
                        (200, "teal"), (255, "blue"), (290, "purple"), (335, "pink"), (361, "red")]:
        if hue < limit:
            base = name
            break
    else:  # pragma: no cover
        base = "red"
    if base == "orange" and v < 0.6:
        return "brown"
    if base in ("blue", "purple", "red") and v < 0.4:
        return f"dark {base}" if base != "blue" else "navy"
    return base


@dataclass
class FabricAnalysis:
    dominant_color: str = "#cccccc"
    palette: list[str] = field(default_factory=list)
    color_names: list[str] = field(default_factory=list)
    fabric_type: str = ""
    pattern: str = ""
    pattern_description: str = ""
    embroidery: str = "none"
    summary: str = ""
    recommendations: dict[str, str] = field(default_factory=dict)
    source: str = "local"  # "groq" | "local"
    model: str = ""
    warning: str = ""      # transient; never persisted

    def to_json(self) -> str:
        data = asdict(self)
        data["warning"] = ""
        return json.dumps(data)

    @classmethod
    def from_json(cls, text: str) -> "FabricAnalysis":
        data = json.loads(text)
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)


def analyze_local(img: Image.Image, n_colors: int = 5) -> FabricAnalysis:
    """Offline analysis: dominant colours and a crude pattern-density guess."""
    small = img.convert("RGB").resize((96, 96))
    quant = small.quantize(colors=n_colors, method=Image.Quantize.MEDIANCUT)
    palette_flat = quant.getpalette() or []
    counts = sorted(quant.getcolors() or [], reverse=True)
    palette: list[tuple[int, int, int]] = []
    for _count, idx in counts:
        rgb = tuple(palette_flat[idx * 3: idx * 3 + 3])
        if len(rgb) == 3:
            palette.append(rgb)  # type: ignore[arg-type]
    if not palette:
        palette = [tuple(int(v) for v in ImageStat.Stat(small).mean[:3])]  # type: ignore[misc]

    edges = small.convert("L").filter(ImageFilter.FIND_EDGES)
    density = ImageStat.Stat(edges).mean[0]
    pattern = "plain" if density < 6 else ("printed" if density < 22 else "busy print")

    names = [color_name(c) for c in palette]
    return FabricAnalysis(
        dominant_color=rgb_to_hex(palette[0]),
        palette=[rgb_to_hex(c) for c in palette],
        color_names=names,
        pattern=pattern,
        pattern_description=f"{pattern} fabric in {', '.join(dict.fromkeys(names[:3]))}",
        summary=f"A {pattern} fabric dominated by {names[0]}.",
        source="local",
    )


def merge_groq(local: FabricAnalysis, data: dict, model: str) -> FabricAnalysis:
    """Overlay a (validated) Groq JSON answer on the local analysis."""
    result = FabricAnalysis(**{k: getattr(local, k) for k in local.__dataclass_fields__})
    colors = [c for c in (data.get("dominant_colors") or data.get("palette") or []) if is_hex(c)]
    if colors:
        result.palette = [c.lower() for c in colors[:5]]
        result.dominant_color = result.palette[0]
    names = data.get("color_names")
    if isinstance(names, list) and names:
        result.color_names = [str(n)[:30] for n in names[:5]]
    elif colors:
        result.color_names = [color_name(hex_to_rgb(c)) for c in result.palette]
    for key in ("fabric_type", "pattern", "pattern_description", "summary"):
        if isinstance(data.get(key), str) and data[key].strip():
            setattr(result, key, data[key].strip()[:300])
    emb = data.get("embroidery")
    if isinstance(emb, str) and emb.strip():
        result.embroidery = emb.strip()[:200]
    recs = data.get("recommendations")
    if isinstance(recs, dict):
        result.recommendations = {str(k): str(v)[:240] for k, v in recs.items()}
    result.source, result.model = "groq", model
    return result
