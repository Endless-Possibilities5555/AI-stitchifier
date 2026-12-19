"""Procedurally generated sample fabrics so the demo works with zero uploads."""
from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw


def _flower(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, petal, centre) -> None:
    for i in range(6):
        ang = i * math.pi / 3
        px, py = cx + math.cos(ang) * r * 0.62, cy + math.sin(ang) * r * 0.62
        draw.ellipse([px - r * 0.5, py - r * 0.5, px + r * 0.5, py + r * 0.5], fill=petal)
    draw.ellipse([cx - r * 0.3, cy - r * 0.3, cx + r * 0.3, cy + r * 0.3], fill=centre)


def floral(size: int = 800) -> Image.Image:
    rng = random.Random(11)
    img = Image.new("RGB", (size, size), (250, 240, 226))
    d = ImageDraw.Draw(img)
    for _ in range(60):  # leaves
        x, y = rng.randint(0, size), rng.randint(0, size)
        d.ellipse([x, y, x + 46, y + 18], fill=(92, 140, 112))
    for _ in range(34):
        x, y, r = rng.randint(0, size), rng.randint(0, size), rng.randint(22, 44)
        petal = rng.choice([(226, 106, 134), (240, 150, 160), (64, 150, 160)])
        _flower(d, x, y, r, petal, (250, 214, 110))
    return img


def block_print(size: int = 800) -> Image.Image:
    img = Image.new("RGB", (size, size), (34, 52, 104))
    d = ImageDraw.Draw(img)
    step = 80
    for gx in range(0, size + step, step):
        for gy in range(0, size + step, step):
            cx, cy = gx + (step // 2 if (gy // step) % 2 else 0), gy
            d.polygon([(cx, cy - 22), (cx + 22, cy), (cx, cy + 22), (cx - 22, cy)], fill=(236, 232, 218))
            d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=(34, 52, 104))
    return img


def stripes(size: int = 800) -> Image.Image:
    img = Image.new("RGB", (size, size), (232, 178, 56))
    d = ImageDraw.Draw(img)
    for x in range(0, size, 64):
        d.rectangle([x, 0, x + 14, size], fill=(255, 246, 224))
        d.rectangle([x + 28, 0, x + 36, size], fill=(160, 90, 40))
    return img


def paisley_dots(size: int = 800) -> Image.Image:
    rng = random.Random(5)
    img = Image.new("RGB", (size, size), (18, 98, 84))
    d = ImageDraw.Draw(img)
    for _ in range(90):
        x, y = rng.randint(0, size), rng.randint(0, size)
        r = rng.randint(8, 24)
        d.ellipse([x - r, y - r, x + r, y + r], fill=rng.choice([(240, 214, 140), (250, 250, 240), (214, 120, 90)]))
    for _ in range(26):  # teardrop-like paisley accents
        x, y = rng.randint(0, size), rng.randint(0, size)
        d.ellipse([x, y, x + 54, y + 30], fill=(244, 196, 120))
        d.polygon([(x + 50, y + 6), (x + 86, y - 10), (x + 54, y + 26)], fill=(244, 196, 120))
    return img


SAMPLE_PRODUCTS = [
    {
        "name": "Summer Bloom Printed Lawn 3PC",
        "fabric_type": "Lawn", "color": "Cream", "pattern": "Floral", "price": 6500,
        "description": "Soft premium lawn with a hand-drawn floral print on a cream base.",
        "make": floral,
    },
    {
        "name": "Indigo Block Print Cotton 3PC",
        "fabric_type": "Cotton", "color": "Indigo", "pattern": "Geometric", "price": 5800,
        "description": "Breathable cotton with a classic diamond block print.",
        "make": block_print,
    },
    {
        "name": "Golden Stripe Khaddar 3PC",
        "fabric_type": "Cotton", "color": "Mustard", "pattern": "Striped", "price": 7200,
        "description": "Warm mustard base with contrast pinstripes.",
        "make": stripes,
    },
    {
        "name": "Emerald Paisley Dots Lawn 3PC",
        "fabric_type": "Lawn", "color": "Emerald", "pattern": "Printed", "price": 6900,
        "description": "Emerald lawn scattered with golden dots and paisley accents.",
        "make": paisley_dots,
    },
]
