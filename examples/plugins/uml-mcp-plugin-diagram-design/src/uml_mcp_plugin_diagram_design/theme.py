"""The upstream dark skin, applied to a drawing made in the default (light) skin.

``style-guide.md`` names every token by role and gives a light and a dark value for each;
its inversion rule turns any ``rgba(45,49,66, a)`` into ``rgba(245,245,245, a)``. This
module swaps each light value for its dark counterpart in attributes, inline ``style``
and ``<style>`` rules. Unknown colours are left alone, so a drawing that strays from the
palette keeps its own colours rather than gaining wrong ones.

White is the one colour whose role depends on where it sits: as a shape fill it is a
lifted node surface (``paper-2`` in dark), as text it is text on an ink or accent fill,
which flips to dark ``paper`` so it still reads once those fills turn light.
"""

from __future__ import annotations

import re

__all__ = ["HEX", "RGB", "dark"]

PAPER_2 = "#393e53"
TEXT_ON_FILL = "#2d3142"

# Light hex -> dark hex, from the style guide's role table and series palette.
HEX = {
    "#f5f5f5": "#2d3142",  # paper
    "#ececec": "#393e53",  # paper-2
    "#2d3142": "#f5f5f5",  # ink
    "#3d4460": "#dcdee5",  # ink, slightly lifted (high-level banners)
    "#111111": "#111111",  # ink-strong, on warm accent fills in both skins
    "#4f5d75": "#bfc0c0",  # muted
    "#5a6580": "#949eb2",  # soft
    "#bfc0c0": "#5d6172",  # rule-solid: dark rgba(191,192,192,0.25) composited on paper
    "#bf4520": "#f08a59",  # accent
    "#2e5aa8": "#739fdf",  # link
    "#7c8f6f": "#9caf8f",  # series-1
    "#5e7a9b": "#82a0c0",  # series-2
    "#b8915a": "#d3ad7a",  # series-3
    "#9c6b50": "#b88670",  # series-4
    "#6e6479": "#8d8298",  # series-5
}

# Light rgb triple of an rgba() -> dark triple; the alpha is kept.
RGB = {
    (45, 49, 66): (245, 245, 245),  # ink tints
    (245, 245, 245): (45, 49, 66),  # paper tints
    (191, 69, 32): (240, 138, 89),  # accent tints
    (79, 93, 117): (191, 192, 192),  # muted tints
    (90, 101, 128): (148, 158, 178),  # soft tints
    (124, 143, 111): (156, 175, 143),  # series-1
    (94, 122, 155): (130, 160, 192),  # series-2
    (184, 145, 90): (211, 173, 122),  # series-3
    (156, 107, 80): (184, 134, 112),  # series-4
    (110, 100, 121): (141, 130, 152),  # series-5
}

_WHITE = {"#ffffff", "#fff", "white"}
_COLOR = re.compile(
    r"(?<![\w-])(?:#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})(?![\w-])"
    r"|rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(,\s*[\d.]+\s*)?\)"
    r"|(?<=[=:\"'])\s*white(?=\s*[\"';}])",
    re.IGNORECASE,
)
_TAG = re.compile(r"<([A-Za-z][\w:-]*)\b[^<>]*>")
_STYLE = re.compile(r"(<style\b[^>]*>)(.*?)(</style>)", re.IGNORECASE | re.DOTALL)
_RULE = re.compile(r"\{[^{}]*\}")
_TEXT_TAGS = {"text", "tspan", "textPath"}


def _recolor(chunk: str, *, text: bool) -> str:
    def swap(match: re.Match[str]) -> str:
        token = match.group(0)
        value = token.strip().lower()
        if value in _WHITE:
            return token.replace(token.strip(), TEXT_ON_FILL if text else PAPER_2)
        if match.group(1) is not None:
            rgb = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
            if rgb not in RGB:
                return token
            r, g, b = RGB[rgb]
            alpha = match.group(4)
            if alpha is None:
                return f"rgb({r},{g},{b})"
            return f"rgba({r},{g},{b},{alpha.lstrip(',').strip()})"
        return HEX.get(value, token)

    return _COLOR.sub(swap, chunk)


def dark(svg: str) -> str:
    """Return ``svg`` recoloured from the light skin to the upstream dark skin.

    Tags are recoloured attribute by attribute; ``<style>`` rules one at a time, a rule
    that sets a ``font`` counting as text. Text content is never touched.
    """

    def tag(match: re.Match[str]) -> str:
        return _recolor(match.group(0), text=match.group(1) in _TEXT_TAGS)

    def rule(match: re.Match[str]) -> str:
        return _recolor(match.group(0), text="font" in match.group(0))

    # With three groups, split yields: markup, <style ...>, css, </style>, markup...
    parts = _STYLE.split(svg)
    for index in range(0, len(parts), 4):
        parts[index] = _TAG.sub(tag, parts[index])
    for index in range(2, len(parts), 4):
        parts[index] = _RULE.sub(rule, parts[index])
    return "".join(parts)
