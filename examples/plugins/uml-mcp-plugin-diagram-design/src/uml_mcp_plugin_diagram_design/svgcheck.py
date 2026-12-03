"""Validate a hand-drawn diagram-design SVG before it is served.

The source is one ``<svg>`` element written by an agent from a type guide. It is
rejected, never silently rewritten, when it breaks the single-file safety rules of the
upstream ``self_check.py`` (no scripts, event handlers, remote assets or HTML islands)
or its accessible-SVG contract (a ``viewBox`` plus ``<title>`` and ``<desc>``). One
house-style rule is also enforced because it is checkable: shadows are out.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from xml.etree import ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
MAX_BYTES = 400_000
MAX_ELEMENTS = 8_000

_FORBIDDEN = {
    "script": "scripts are not allowed",
    "foreignobject": "foreignObject is not allowed; use <text> and <tspan>",
    "iframe": "iframe is not allowed",
    "object": "object is not allowed",
    "embed": "embed is not allowed",
    "audio": "audio is not allowed",
    "video": "video is not allowed",
    "feDropShadow": "shadows are out; use a 1px border instead",
}
_SHADOW_CSS = re.compile(r"drop-shadow|box-shadow", re.IGNORECASE)
_REMOTE = re.compile(r"(?:https?:)?//", re.IGNORECASE)
_CSS_URL = re.compile(r"url\(\s*['\"]?([^)'\"]*)", re.IGNORECASE)
_IMPORT = re.compile(r"@import\b", re.IGNORECASE)
_JS = re.compile(r"^\s*(javascript|vbscript|data:text/html)", re.IGNORECASE)
_NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
_VIEWBOX = re.compile(
    rf"^\s*({_NUMBER})[\s,]+({_NUMBER})[\s,]+({_NUMBER})[\s,]+({_NUMBER})\s*$"
)


@dataclass(frozen=True)
class Drawing:
    """A checked source: the SVG text and what the page shell needs from it."""

    svg: str
    title: str
    description: str
    width: float
    height: float


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(node: ET.Element | None) -> str:
    return " ".join("".join(node.itertext()).split()) if node is not None else ""


def check(code: str) -> tuple[Drawing | None, list[str]]:
    """Return the drawing and an empty list, or ``None`` and one message per problem."""
    text = (code or "").strip()
    if text.startswith("<?xml"):
        text = text[text.index("?>") + 2 :].strip()
    if not text:
        return None, ["source is empty; send one <svg> element"]
    if len(text.encode("utf-8")) > MAX_BYTES:
        return None, [f"source is over {MAX_BYTES // 1000} KB; split the diagram"]
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        return None, ["DOCTYPE and entity declarations are not allowed"]
    if not text.startswith("<svg"):
        return None, ["source must start with <svg> (no HTML page around it)"]
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        line, column = exc.position
        return None, [f"not well-formed SVG at line {line}, column {column}: {exc.msg}"]
    if root.tag != f"{{{SVG_NS}}}svg":
        return None, [f'root <svg> needs xmlns="{SVG_NS}"']

    errors: list[str] = []
    box = _VIEWBOX.match(root.get("viewBox") or "")
    width = height = 0.0
    if not box:
        errors.append('add viewBox="0 0 <width> <height>" to the root <svg>')
    else:
        width, height = float(box[3]), float(box[4])
        if width <= 0 or height <= 0:
            errors.append("viewBox width and height must be positive")

    children = {_local(child.tag): child for child in reversed(root)}
    title, description = _text(children.get("title")), _text(children.get("desc"))
    if not title:
        errors.append("add a <title> as a direct child of <svg>: the diagram's name")
    if not description:
        errors.append(
            "add a <desc> as a direct child of <svg>: one sentence on what it shows"
        )

    seen: set[str] = set()
    count = 0
    for element in root.iter():
        count += 1
        tag = _local(element.tag)
        reason = _FORBIDDEN.get(tag) or _FORBIDDEN.get(tag.lower())
        if reason and reason not in seen:
            seen.add(reason)
            errors.append(f"<{tag}>: {reason}")
        if (
            tag == "filter"
            and "shadow" not in seen
            and any(
                _local(c.tag) in {"feGaussianBlur", "feOffset"} for c in element.iter()
            )
        ):
            seen.add("shadow")
            errors.append(
                f'<filter id="{element.get("id", "")}">: shadows and blurs are out; '
                "use a 1px border instead"
            )
        for name, value in element.attrib.items():
            key = _local(name).lower()
            if key.startswith("on"):
                if key not in seen:
                    seen.add(key)
                    errors.append(f"<{tag} {key}>: event handlers are not allowed")
            elif key == "href":
                if _JS.match(value):
                    errors.append(f"<{tag} href>: script URLs are not allowed")
                elif tag != "a" and _REMOTE.match(value):
                    errors.append(
                        f"<{tag} href={value[:60]!r}>: remote assets are not allowed; "
                        "inline them as data: URLs or draw them"
                    )
        css = " ".join(
            filter(
                None, [element.get("style"), element.text if tag == "style" else None]
            )
        )
        if css:
            if _IMPORT.search(css) and "import" not in seen:
                seen.add("import")
                errors.append("@import is not allowed in <style>")
            for url in _CSS_URL.findall(css):
                if _REMOTE.match(url) and "css-url" not in seen:
                    seen.add("css-url")
                    errors.append(f"url({url[:60]}): remote assets are not allowed")
            if _SHADOW_CSS.search(css) and "shadow" not in seen:
                seen.add("shadow")
                errors.append("shadows are out; use a 1px border instead")
    if count > MAX_ELEMENTS:
        errors.append(f"{count} elements is over {MAX_ELEMENTS}; split the diagram")
    if errors:
        return None, errors
    return Drawing(text, title, description, width, height), []
