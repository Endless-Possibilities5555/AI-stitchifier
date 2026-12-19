"""Default stitching-design templates (admin can edit/extend them in the UI)."""
from __future__ import annotations

# ``style`` must be a key of ``ai.silhouette.STYLES``.
DEFAULT_TEMPLATES: list[dict] = [
    {
        "key": "straight_shirt",
        "name": "Straight Shirt",
        "description": "Classic straight-cut shirt with matching trousers.",
        "prompt_hint": "classic straight-cut knee-length kameez with short sleeves and straight trousers",
        "style": "straight",
        "sort_order": 1,
    },
    {
        "key": "a_line",
        "name": "A-Line Shirt",
        "description": "Elegant flared A-line silhouette.",
        "prompt_hint": "flared A-line kameez with straight trousers",
        "style": "aline",
        "sort_order": 2,
    },
    {
        "key": "angrakha",
        "name": "Angrakha",
        "description": "Traditional overlapping front design.",
        "prompt_hint": "traditional angrakha kameez with an overlapping wrap front and churidar trousers",
        "style": "angrakha",
        "sort_order": 3,
    },
    {
        "key": "long_frock",
        "name": "Long Frock",
        "description": "Long flowing flared dress.",
        "prompt_hint": "long flared full-length frock with a fitted bodice",
        "style": "frock",
        "sort_order": 4,
    },
    {
        "key": "short_gharara",
        "name": "Short Shirt with Gharara",
        "description": "Short shirt paired with a traditional gharara.",
        "prompt_hint": "short hip-length kameez paired with a flared gharara",
        "style": "short_gharara",
        "sort_order": 5,
    },
]
