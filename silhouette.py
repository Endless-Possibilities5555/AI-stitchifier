"""Fabric-exact garment renderer (Pillow + NumPy, no GPU or network needed).

The customer's *actual fabric image* is tiled (mirror-tiled, so seams are
invisible) into stylised garment silhouettes. Because the pixels come straight
from the product photo, colours, prints and embroidery are preserved by
construction - this is the app's "fabric identity first" guarantee.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

BASE_W, BASE_H = 768, 1024
CX = 384
SKIN = (226, 196, 178)
HAIR = (52, 38, 34)
SANDAL = (96, 74, 64)
OUTLINE = (58, 46, 46)
Point = tuple[float, float]


# ----------------------------------------------------------------- geometry
def _chaikin(points: list[Point], iterations: int = 2) -> list[Point]:
    """Round a closed polygon's corners (Chaikin corner cutting)."""
    pts = points
    for _ in range(iterations):
        out: list[Point] = []
        for i, p in enumerate(pts):
            q = pts[(i + 1) % len(pts)]
            out.append((0.75 * p[0] + 0.25 * q[0], 0.75 * p[1] + 0.25 * q[1]))
            out.append((0.25 * p[0] + 0.75 * q[0], 0.25 * p[1] + 0.75 * q[1]))
        pts = out
    return pts


def _shirt(hem_y: float, hem_half: float, waist_half: float = 64, sleeve_y: float = 345) -> list[Point]:
    return [
        (362, 182), (296, 198), (252, sleeve_y - 15), (292, sleeve_y), (314, 292),
        (CX - waist_half, 430), (CX - hem_half, hem_y),
        (CX + hem_half, hem_y), (CX + waist_half, 430), (454, 292),
        (476, sleeve_y), (516, sleeve_y - 15), (472, 198), (406, 182), (384, 206),
    ]


def _trouser(ankle_out: float = 74, ankle_in: float = 14) -> list[Point]:
    return [(324, 500), (444, 500), (CX + ankle_out, 950), (CX + ankle_in, 950), (CX, 640),
            (CX - ankle_in, 950), (CX - ankle_out, 950)]


# ---------------------------------------------------------------- materials
def _mirror_tile(img: Image.Image, width_px: int) -> Image.Image:
    """Scale *img* to *width_px* and mirror it 2x2 so tiling has no seams."""
    h = max(1, round(img.height * width_px / img.width))
    base = img.resize((width_px, h), Image.Resampling.LANCZOS)
    tile = Image.new("RGB", (width_px * 2, h * 2))
    tile.paste(base, (0, 0))
    tile.paste(ImageOps.mirror(base), (width_px, 0))
    tile.paste(ImageOps.flip(base), (0, h))
    tile.paste(ImageOps.flip(ImageOps.mirror(base)), (width_px, h))
    return tile


def _tile_canvas(tile: Image.Image, size: tuple[int, int], offset: tuple[int, int] = (0, 0)) -> Image.Image:
    canvas = Image.new("RGB", size)
    ox, oy = offset[0] % tile.width, offset[1] % tile.height
    for x in range(-ox, size[0], tile.width):
        for y in range(-oy, size[1], tile.height):
            canvas.paste(tile, (x, y))
    return canvas


def prepare_fabric(img: Image.Image) -> Image.Image:
    """Trim the border and limit extreme aspect ratios of the fabric photo."""
    img = img.convert("RGB")
    w, h = img.size
    mx, my = int(w * 0.04), int(h * 0.04)
    img = img.crop((mx, my, w - mx, h - my))
    w, h = img.size
    if h > w * 1.6:  # tall photo -> keep the central part
        top = (h - int(w * 1.6)) // 2
        img = img.crop((0, top, w, top + int(w * 1.6)))
    elif w > h * 1.6:
        left = (w - int(h * 1.6)) // 2
        img = img.crop((left, 0, left + int(h * 1.6), h))
    return img


def _shade(size: tuple[int, int], bbox: tuple[float, float, float, float],
           folds: list[float], strength: float) -> Image.Image:
    """Soft cloth shading (darker towards the edges + vertical folds)."""
    w, h = size
    x = np.arange(w, dtype=np.float32)
    cx = (bbox[0] + bbox[2]) / 2
    half = max((bbox[2] - bbox[0]) / 2, 1.0)
    col = 1.0 - strength * np.clip(np.abs(x - cx) / half, 0, 1.4) ** 2
    for fx in folds:
        col -= 0.07 * np.exp(-(((x - fx) / (max(w, 1) * 0.008)) ** 2))
    y = np.arange(h, dtype=np.float32)
    row = 1.0 - 0.06 * np.clip((y - bbox[1]) / max(bbox[3] - bbox[1], 1.0), 0, 1)
    arr = np.clip(np.outer(row, col), 0.55, 1.0) * 255
    return Image.fromarray(arr.astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(max(w // 400, 1)))


def _background(size: tuple[int, int], s: int) -> Image.Image:
    w, h = size
    top, bottom = np.array([248, 243, 238], np.float32), np.array([226, 217, 208], np.float32)
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    arr = (top * (1 - t) + bottom * t) * np.ones((1, w, 1), np.float32)
    img = Image.fromarray(arr.astype(np.uint8), "RGB")
    shadow = Image.new("L", size, 0)
    ImageDraw.Draw(shadow).ellipse([(CX - 230) * s, 968 * s, (CX + 230) * s, 1004 * s], fill=110)
    shadow = shadow.filter(ImageFilter.GaussianBlur(14 * s))
    img.paste((70, 60, 56), (0, 0), shadow)
    return img


# -------------------------------------------------------------------- scene
class _Scene:
    def __init__(self, fabric: Image.Image, trouser_rgb: tuple[int, int, int], trouser_mode: str,
                 pattern_scale: float, scale: int) -> None:
        self.s = scale
        self.size = (BASE_W * scale, BASE_H * scale)
        self.canvas = _background(self.size, scale)
        self.draw = ImageDraw.Draw(self.canvas)
        self.trouser_rgb, self.trouser_mode = trouser_rgb, trouser_mode
        tile_w = max(32, int(380 * scale * max(0.3, min(pattern_scale, 3.0))))
        self._tile = _mirror_tile(fabric, tile_w)
        self._cache: dict[tuple[str, tuple[int, int]], Image.Image] = {}

    # helpers
    def pts(self, points: list[Point]) -> list[Point]:
        return [(x * self.s, y * self.s) for x, y in points]

    def _material(self, material: str, offset: tuple[int, int]) -> Image.Image:
        if material == "fabric":
            key = ("fabric", offset)
            if key not in self._cache:
                self._cache[key] = _tile_canvas(self._tile, self.size, (offset[0] * self.s, offset[1] * self.s))
            return self._cache[key]
        rgb = self.trouser_rgb
        if material == "accent":
            rgb = tuple(int(c * 0.55) for c in self.trouser_rgb)  # type: ignore[assignment]
        return Image.new("RGB", self.size, rgb)

    # drawing primitives
    def mannequin(self) -> None:
        s, d = self.s, self.draw
        for sign in (-1, 1):  # arms
            sx, ex, hx = CX + sign * 100, CX + sign * 122, CX + sign * 126
            d.line([(sx * s, 215 * s), (ex * s, 420 * s), (hx * s, 560 * s)], fill=SKIN, width=30 * s, joint="curve")
            for px, py in ((sx, 215), (hx, 560)):
                d.ellipse([(px - 15) * s, (py - 15) * s, (px + 15) * s, (py + 15) * s], fill=SKIN)
            d.ellipse([(hx - 16) * s, 560 * s, (hx + 16) * s, 598 * s], fill=SKIN)
        d.rectangle([(CX - 13) * s, 146 * s, (CX + 13) * s, 192 * s], fill=SKIN)           # neck
        d.ellipse([(CX - 50) * s, 58 * s, (CX + 50) * s, 150 * s], fill=HAIR)               # hair
        d.ellipse([(CX - 38) * s, 74 * s, (CX + 38) * s, 152 * s], fill=SKIN)               # face
        d.ellipse([(CX - 20) * s, 40 * s, (CX + 20) * s, 74 * s], fill=HAIR)                # bun
        d.polygon(self.pts([(CX - 42, 100), (CX + 42, 100), (CX + 30, 80), (CX - 30, 80)]), fill=HAIR)
        for sign in (-1, 1):  # feet
            fx = CX + sign * 36
            d.ellipse([(fx - 22) * s, 962 * s, (fx + 22) * s, 984 * s], fill=SANDAL)

    def piece(self, points: list[Point], material: str = "fabric", offset: tuple[int, int] = (0, 0),
              strength: float = 0.2, folds: list[float] | None = None, alpha: float = 1.0,
              rounds: int = 2, outline: bool = True) -> None:
        poly = _chaikin(self.pts(points), rounds)
        mask = Image.new("L", self.size, 0)
        ImageDraw.Draw(mask).polygon(poly, fill=255)
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        bbox = (min(xs), min(ys), max(xs), max(ys))
        shade = _shade(self.size, bbox, [f * self.s for f in (folds or [])], strength)
        shaded = ImageChops.multiply(self._material(material, offset), Image.merge("RGB", (shade, shade, shade)))
        paint_mask = mask if alpha >= 1 else mask.point(lambda v: int(v * alpha))
        self.canvas.paste(shaded, (0, 0), paint_mask)
        if outline:
            k = 2 * self.s + 1
            edge = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(k)), mask.filter(ImageFilter.MinFilter(k)))
            self.canvas.paste(OUTLINE, (0, 0), edge.point(lambda v: int(v * 0.55)))

    def line(self, p1: Point, p2: Point, width: float = 2, alpha: int = 90) -> None:
        layer = Image.new("L", self.size, 0)
        ImageDraw.Draw(layer).line([(p1[0] * self.s, p1[1] * self.s), (p2[0] * self.s, p2[1] * self.s)],
                                   fill=alpha, width=max(1, int(width * self.s)))
        self.canvas.paste(OUTLINE, (0, 0), layer)

    def trouser_material(self) -> str:
        return "fabric" if self.trouser_mode == "fabric" else "plain"

    def dupatta(self) -> None:
        self.piece([(292, 190), (332, 194), (338, 430), (318, 800), (258, 818), (266, 540)],
                   offset=(150, 90), strength=0.12, folds=[290, 312], alpha=0.95)


# ------------------------------------------------------------------- styles
def _style_straight(sc: _Scene) -> None:
    sc.piece(_trouser(74, 14), sc.trouser_material(), (40, 0), 0.22, [CX])
    sc.piece(_shirt(640, 82), folds=[340, 384, 428])
    sc.dupatta()


def _style_aline(sc: _Scene) -> None:
    sc.piece(_trouser(74, 14), sc.trouser_material(), (40, 0), 0.22, [CX])
    sc.piece(_shirt(700, 158, 62), strength=0.24, folds=[300, 342, 384, 426, 468])
    sc.dupatta()


def _style_angrakha(sc: _Scene) -> None:
    sc.piece(_trouser(58, 14), sc.trouser_material(), (40, 0), 0.22, [CX])
    sc.piece(_shirt(704, 124, 62), strength=0.22, folds=[330, 384, 440])
    flap = [(362, 182), (296, 198), (314, 292), (322, 430), (262, 704), (448, 704), (452, 440)]
    sc.piece(flap, offset=(60, 40), strength=0.2, folds=[300, 350])
    sc.line((362, 184), (452, 440), width=3, alpha=130)
    for dx in (0, 16):
        sc.draw.ellipse([(450 + dx) * sc.s, 436 * sc.s, (460 + dx) * sc.s, 446 * sc.s], fill=OUTLINE)
    sc.dupatta()


def _style_frock(sc: _Scene) -> None:
    sc.piece(_shirt(952, 196, 62), strength=0.26, folds=[250, 300, 350, 384, 420, 470, 520])
    sc.line((322, 432), (446, 432), width=3, alpha=120)
    sc.dupatta()


def _style_short_gharara(sc: _Scene) -> None:
    gharara = [(324, 500), (444, 500), (454, 720), (CX + 170, 954), (CX - 170, 954), (314, 720)]
    sc.piece(gharara, sc.trouser_material(), (30, 10), 0.26, [250, 300, 340, 384, 428, 470, 520])
    sc.piece([(314, 712), (454, 712), (458, 732), (310, 732)], "accent", strength=0.1, rounds=1)
    sc.line((CX, 732), (CX, 950), width=2, alpha=110)
    sc.piece(_shirt(540, 90, 66), folds=[345, 384, 424])
    sc.dupatta()


STYLES: dict[str, Callable[[_Scene], None]] = {
    "straight": _style_straight,
    "aline": _style_aline,
    "angrakha": _style_angrakha,
    "frock": _style_frock,
    "short_gharara": _style_short_gharara,
}


def render_design(fabric: Image.Image, style: str, trouser_rgb: tuple[int, int, int] = (200, 200, 200),
                  trouser_mode: str = "plain", pattern_scale: float = 1.0, supersample: int = 1) -> Image.Image:
    """Render one stitched-design preview (768x1024 RGB) using the real fabric."""
    scale = 2 if supersample >= 2 else 1
    scene = _Scene(prepare_fabric(fabric), trouser_rgb, trouser_mode, pattern_scale, scale)
    scene.mannequin()
    STYLES.get(style, _style_straight)(scene)
    result = scene.canvas
    if scale > 1:
        result = result.resize((BASE_W, BASE_H), Image.Resampling.LANCZOS)
    return result


def _hist(img: Image.Image) -> np.ndarray:
    arr = np.asarray(img.convert("RGB").resize((128, 128)), dtype=np.uint8) >> 6  # 4 levels/channel
    idx = arr[..., 0].astype(np.int32) * 16 + arr[..., 1].astype(np.int32) * 4 + arr[..., 2]
    hist = np.bincount(idx.ravel(), minlength=64).astype(np.float64)
    return hist / hist.sum()


def fabric_match_score(fabric: Image.Image, rendered: Image.Image) -> float:
    """0-100 colour similarity between the fabric and the garment (torso) area."""
    w, h = rendered.size
    torso = rendered.crop((int(w * 0.40), int(h * 0.22), int(w * 0.60), int(h * 0.58)))
    return round(float(np.minimum(_hist(prepare_fabric(fabric)), _hist(torso)).sum()) * 100, 1)
