"""UML-MCP plugin: the 54 editorial diagram types of diagram-design.

A port of `cathrynlavery/diagram-design <https://github.com/cathrynlavery/diagram-design>`_
(MIT, Cathryn Lavery). Each visual type is its own ``diagram_type``, named
``design_<type>`` (``design_architecture``, ``design_quadrant``, ``design_sankey``...).

The source of every type is one hand-drawn ``<svg>``, the way the upstream skill works:
the agent reads the type's guide (its agent skill), draws the SVG in the house style and
sends it. The plugin checks it (safety, ``viewBox``, ``<title>``, ``<desc>``, no
shadows) and serves it as ``svg`` or as an ``html`` page with the editorial eyebrow and
serif title. Nothing executes and nothing is fetched.
"""

from __future__ import annotations

import json
from functools import cache
from importlib import resources
from typing import Any

from mcp_core.plugins import DiagramTypeSpec, RenderOutput

from .page import page, standalone
from .svgcheck import check

__all__ = ["PREFIX", "DiagramDesignRenderer", "catalog"]

PREFIX = "design_"
SCHEMA = "urn:uml-mcp:diagram-design:svg:1"
TEMPLATE = """<svg viewBox="0 0 960 600" xmlns="http://www.w3.org/2000/svg" role="img" aria-labelledby="d-title d-desc">
  <title id="d-title">Diagram title</title>
  <desc id="d-desc">One sentence describing what the diagram shows.</desc>
  <defs>
    <marker id="arrow" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto"><polygon points="0 0, 8 3, 0 6" fill="#4f5d75"/></marker>
    <pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="0.9" fill="rgba(45,49,66,0.10)"/></pattern>
  </defs>
  <rect width="100%" height="100%" fill="#f5f5f5"/>
  <rect width="100%" height="100%" fill="url(#dots)" opacity="0.55"/>
  <line x1="300" y1="300" x2="572" y2="300" stroke="#4f5d75" stroke-width="1" marker-end="url(#arrow)"/>
  <rect x="160" y="270" width="140" height="60" rx="6" fill="#ffffff" stroke="#2d3142" stroke-width="1"/>
  <text x="230" y="305" text-anchor="middle" font-family="Geist, system-ui, sans-serif" font-size="13" font-weight="600" fill="#2d3142">Source</text>
  <rect x="580" y="270" width="140" height="60" rx="6" fill="rgba(191,69,32,0.08)" stroke="#bf4520" stroke-width="1"/>
  <text x="650" y="305" text-anchor="middle" font-family="Geist, system-ui, sans-serif" font-size="13" font-weight="600" fill="#2d3142">Focal node</text>
</svg>
"""


@cache
def catalog() -> dict[str, Any]:
    """The vendored upstream catalog: commit, and label and use per type key."""
    text = resources.files(__package__).joinpath("catalog.json").read_text("utf-8")
    return json.loads(text)


@cache
def _example(key: str) -> str:
    return (
        resources.files(__package__)
        .joinpath("examples", f"{key}.svg")
        .read_text("utf-8")
    )


def type_name(key: str) -> str:
    return PREFIX + key.replace("-", "_")


class DiagramDesignRenderer:
    """One ``design_*`` diagram type per upstream visual type; html or svg."""

    name = "diagram-design"

    def __init__(self) -> None:
        self.labels: dict[str, str] = {}
        self.keys: dict[str, str] = {}
        self.diagram_types: dict[str, DiagramTypeSpec] = {}
        for key, entry in catalog()["types"].items():
            name = type_name(key)
            self.keys[name] = key
            self.labels[name] = entry["label"]
            self.diagram_types[name] = DiagramTypeSpec(
                f"{entry['label']} in the diagram-design editorial style: "
                f"{entry['use']}. Source is one hand-drawn SVG; html or svg",
                ("html", "svg"),
                example=_example(key),
                template=TEMPLATE,
                version="1.0.0",
                source_schema=SCHEMA,
                security_profile="static",
                renderer_capabilities_version=2,
            )

    def validate(self, diagram_type: str, code: str) -> list[str]:
        if diagram_type not in self.diagram_types:
            return [f"unknown diagram type {diagram_type!r}"]
        return check(code)[1]

    def render(self, diagram_type: str, code: str, output_format: str) -> RenderOutput:
        if diagram_type not in self.diagram_types:
            raise ValueError(f"unknown diagram type {diagram_type!r}")
        if output_format not in {"html", "svg"}:
            raise ValueError(f"{diagram_type} renders html or svg")
        drawing, errors = check(code)
        if drawing is None:
            raise ValueError(f"invalid {diagram_type} source: " + "; ".join(errors))
        if output_format == "html":
            return RenderOutput(
                page(drawing, self.labels[diagram_type]).encode("utf-8"),
                "text/html; charset=utf-8",
            )
        return RenderOutput(standalone(drawing).encode("utf-8"), "image/svg+xml")
