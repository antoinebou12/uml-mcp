"""The diagram-design plugin: 54 types, their upstream examples, and the SVG checker."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SRC = str(ROOT / "examples" / "plugins" / "uml-mcp-plugin-diagram-design" / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from uml_mcp_plugin_diagram_design import (
    PREFIX,
    TEMPLATE,
    DiagramDesignRenderer,
    catalog,
    theme,
)
from uml_mcp_plugin_diagram_design.svgcheck import MAX_BYTES, check

_spec = importlib.util.spec_from_file_location(
    "vendor_diagram_design", ROOT / "scripts" / "vendor_diagram_design.py"
)
assert _spec and _spec.loader
vendor = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vendor)

RENDERER = DiagramDesignRenderer()
TYPES = sorted(RENDERER.diagram_types)
SVG = "http://www.w3.org/2000/svg"


def drawing(body: str = "", head: str = "", root: str = "") -> str:
    return (
        f'<svg xmlns="{SVG}" viewBox="0 0 400 200"{root}>'
        f"{head or '<title>T</title><desc>D</desc>'}"
        f'<rect width="400" height="200" fill="#f5f5f5"/>{body}</svg>'
    )


def test_every_upstream_type_is_its_own_diagram_type():
    meta = catalog()
    assert meta["upstream"] == "https://github.com/cathrynlavery/diagram-design"
    assert len(meta["commit"]) == 40
    assert len(TYPES) == len(meta["types"]) == 54
    assert all(t.startswith(PREFIX) and t.isidentifier() for t in TYPES)
    for expected in (
        "design_architecture",
        "design_flowchart",
        "design_sequence",
        "design_quadrant",
        "design_sankey",
        "design_wardley",
        "design_procedure_chart",
    ):
        assert expected in TYPES
    spec = RENDERER.diagram_types["design_quadrant"]
    assert spec.formats == ("html", "svg")
    assert spec.security_profile == "static"
    assert "Two-axis positioning" in spec.description


@pytest.mark.parametrize("dtype", TYPES)
def test_upstream_example_validates_and_renders(dtype):
    example = RENDERER.diagram_types[dtype].example
    assert example and RENDERER.validate(dtype, example) == []
    svg = RENDERER.render(dtype, example, "svg")
    assert svg.mime_type == "image/svg+xml"
    root = ET.fromstring(svg.content)
    assert root.tag == f"{{{SVG}}}svg"
    assert float(root.get("width", 0)) > 0 and float(root.get("height", 0)) > 0
    page = RENDERER.render(dtype, example, "html")
    html = page.content.decode()
    assert page.mime_type.startswith("text/html")
    assert html.startswith("<!doctype html>")
    assert f"{RENDERER.labels[dtype]} · Diagram Design" in html
    assert "<script" not in html.lower() and "googleapis" not in html


def test_template_validates_for_every_type():
    assert all(RENDERER.diagram_types[t].template == TEMPLATE for t in TYPES)
    assert RENDERER.validate("design_flowchart", TEMPLATE) == []


def test_page_title_and_size_come_from_the_svg():
    source = drawing(head="<title>Q2 &amp; Q3 bets</title><desc>Four bets.</desc>")
    html = RENDERER.render("design_quadrant", source, "html").content.decode()
    assert "<title>Q2 &amp; Q3 bets</title>" in html
    assert "<h1>Q2 &amp; Q3 bets</h1>" in html
    assert "Quadrant · Diagram Design" in html
    svg = RENDERER.render("design_quadrant", source, "svg").content.decode()
    assert svg.startswith(
        f'<svg xmlns="{SVG}" viewBox="0 0 400 200" width="400" height="200"'
    )
    sized = drawing(root=' width="800" height="400"')
    out = RENDERER.render("design_quadrant", sized, "svg").content.decode()
    assert out.count("width=") == 2  # the rect's and the root's own, not a third


def test_an_xml_declaration_and_https_links_are_fine():
    source = '<?xml version="1.0" encoding="UTF-8"?>\n' + drawing(
        '<a href="https://example.com/runbook"><text x="10" y="20">Runbook</text></a>'
    )
    assert RENDERER.validate("design_architecture", source) == []


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("", "source is empty"),
        ("<html><body><svg/></body></html>", "must start with <svg>"),
        ("<svg viewBox='0 0 1 1'><title>x</title>", "not well-formed SVG at line 1"),
        (
            '<svg viewBox="0 0 10 10"><title>T</title><desc>D</desc></svg>',
            "needs xmlns",
        ),
        (
            '<!DOCTYPE svg [<!ENTITY a "aaaa">]><svg xmlns="http://www.w3.org/2000/svg"/>',
            "DOCTYPE and entity",
        ),
        (drawing().replace(' viewBox="0 0 400 200"', ""), "add viewBox"),
        (drawing().replace("0 0 400 200", "0 0 0 200"), "must be positive"),
        (drawing(head="<desc>D</desc>"), "add a <title>"),
        (drawing(head="<title>T</title>"), "add a <desc>"),
        (drawing("<script>alert(1)</script>"), "<script>: scripts are not allowed"),
        (
            drawing('<foreignObject width="9" height="9"><div>x</div></foreignObject>'),
            "foreignObject is not allowed",
        ),
        (drawing('<rect width="1" height="1" onclick="x()"/>'), "event handlers"),
        (drawing('<a href="javascript:alert(1)"><text>x</text></a>'), "script URLs"),
        (
            drawing('<image href="https://evil.example/x.png" width="9" height="9"/>'),
            "remote assets",
        ),
        (
            drawing(
                '<use xlink:href="//cdn.example/sprite.svg#a"/>',
                root=' xmlns:xlink="http://www.w3.org/1999/xlink"',
            ),
            "remote assets",
        ),
        (drawing("<style>@import url(x.css);</style>"), "@import"),
        (
            drawing(
                '<rect width="9" height="9" style="fill:url(https://x.example/p)"/>'
            ),
            "remote assets",
        ),
        (
            drawing('<filter id="s"><feDropShadow dx="1" dy="1"/></filter>'),
            "shadows are out",
        ),
        (
            drawing('<filter id="g"><feGaussianBlur stdDeviation="3"/></filter>'),
            "shadows and blurs are out",
        ),
        (
            drawing(
                '<rect width="9" height="9" style="filter: drop-shadow(0 1px 2px #000)"/>'
            ),
            "shadows are out",
        ),
    ],
)
def test_unsafe_or_incomplete_sources_are_rejected_by_name(source, message):
    errors = RENDERER.validate("design_flowchart", source)
    assert errors, source
    assert any(message in e for e in errors), errors
    with pytest.raises(ValueError, match="invalid design_flowchart source"):
        RENDERER.render("design_flowchart", source, "svg")


def test_every_problem_is_reported_once():
    source = drawing(
        '<script/><script/><rect width="1" height="1" onclick="a()" onmouseover="b()"/>',
        head="<title>T</title>",
    )
    errors = RENDERER.validate("design_flowchart", source)
    assert len(errors) == 4, errors  # desc, script, onclick, onmouseover
    assert sum("script" in e for e in errors) == 1


def test_size_limits():
    big = drawing("<!--" + "x" * MAX_BYTES + "-->")
    assert "split the diagram" in check(big)[1][0]
    many = drawing("<g/>" * 8_001)
    assert any("8000" in e for e in check(many)[1])


def test_unknown_type_and_format():
    assert RENDERER.validate("design_nope", TEMPLATE) == [
        "unknown diagram type 'design_nope'"
    ]
    with pytest.raises(ValueError, match="renders html or svg"):
        RENDERER.render("design_bar", TEMPLATE, "png")
    with pytest.raises(ValueError, match="unknown diagram type"):
        RENDERER.render("design_nope", TEMPLATE, "svg")


# --- vendoring: upstream HTML pages become standalone, valid SVG ---


def test_vendor_reads_the_guide_table():
    table = (
        "| Decision logic with branches | **Flowchart** | "
        "[type-flowchart.md](references/type-flowchart.md) |\n"
        "| Ranked hierarchy | **Pyramid / funnel** | "
        "[type-pyramid.md](references/type-pyramid.md) |\n"
    )
    assert vendor.catalog(table) == {
        "flowchart": {
            "label": "Flowchart",
            "use": "Decision logic with branches",
            "reference": "type-flowchart.md",
        },
        "pyramid": {
            "label": "Pyramid / funnel",
            "use": "Ranked hierarchy",
            "reference": "type-pyramid.md",
        },
    }


def test_vendor_turns_an_example_page_into_valid_svg():
    page = """<!DOCTYPE html><html><head>
<link href="https://fonts.googleapis.com/css2?family=Geist" rel="stylesheet">
<style>
  body { background: #f5f5f5; }
  .frame { max-width: 1200px; }
  svg { width: 100%; }
  svg .node { fill: #fff; } /* used */
  .unused { fill: red; }
  .field-value { font: 400 9px monospace; }
</style></head><body><div class="frame"><h1>Title</h1>
<svg viewBox="0 0 100 50" role="img"><title>A &middot; B</title><desc>D</desc>
<g data-exploded data-origin="1 2"><rect class="node" width="10" height="10"/></g>
<foreignObject x="10" y="20" width="40" height="10"><div xmlns="http://www.w3.org/1999/xhtml" class="field-value" style="line-height:1.25">Ingest</div></foreignObject>
</svg></div></body></html>"""
    svg = vendor.example_svg(page)
    assert svg.startswith(f'<svg xmlns="{SVG}"')
    assert "A · B" in svg and 'data-exploded=""' in svg and 'data-origin="1 2"' in svg
    assert (
        '<text x="10" y="25" dominant-baseline="central" class="field-value">Ingest</text>'
        in svg
    )
    assert "svg .node" in svg and ".field-value" in svg
    assert "unused" not in svg and "max-width" not in svg and "googleapis" not in svg
    assert RENDERER.validate("design_exploded", svg) == []


def test_vendor_refuses_html_labels_it_cannot_convert():
    with pytest.raises(ValueError, match="unconverted foreignObject"):
        vendor._plain_labels(
            '<foreignObject x="1"><p>two</p><p>lines</p></foreignObject>'
        )


def test_vendor_inlines_css_custom_properties():
    """resvg ignores var(): unresolved fills rasterise black."""
    svg, css = vendor.resolve_vars(
        '<rect fill="var(--paper)"/><circle fill="var(--missing, #fff)"/>',
        ":root {--ink:#222;--paper:#f5f5f5;--line:var(--ink)}\n"
        ".node {stroke:var(--line);fill:rgba(0,0,0,.1)}",
    )
    assert svg == '<rect fill="#f5f5f5"/><circle fill="#fff"/>'
    assert css == ".node {stroke:#222;fill:rgba(0,0,0,.1)}"
    with pytest.raises(ValueError, match="unresolved CSS variable"):
        vendor.resolve_vars('<rect fill="var(--nope)"/>', "")


def test_vendored_files_match_the_catalog():
    package = ROOT / "examples/plugins/uml-mcp-plugin-diagram-design"
    examples = package / "src/uml_mcp_plugin_diagram_design/examples"
    keys = set(catalog()["types"])
    assert {p.stem for p in examples.glob("*.svg")} == keys
    for example in examples.glob("*.svg"):
        assert "var(--" not in example.read_text(encoding="utf-8"), example.name
    refs = package / "upstream/references"
    assert {e["reference"] for e in catalog()["types"].values()} <= {
        p.name for p in refs.iterdir()
    }
    assert "MIT License" in (package / "upstream/LICENSE").read_text(encoding="utf-8")
    assert "Cathryn Lavery" in (package / "upstream/LICENSE").read_text(
        encoding="utf-8"
    )


def test_examples_resource_points_to_large_examples(monkeypatch):
    from mcp_core.plugins import loader
    from mcp_core.resources import diagram_resources

    small = RENDERER.diagram_types["design_venn"].example
    large = RENDERER.diagram_types["design_high_level"].example
    assert small and large
    assert len(small.encode()) < diagram_resources.MAX_INLINE_EXAMPLE_BYTES
    assert len(large.encode()) > diagram_resources.MAX_INLINE_EXAMPLE_BYTES
    samples = {"design_venn": small, "design_high_level": large}
    monkeypatch.setattr(
        loader,
        "plugin_sample",
        lambda name, kind: samples.get(name) if kind == "example" else None,
    )
    monkeypatch.setattr(
        diagram_resources.MCP_SETTINGS,
        "diagram_types",
        {**diagram_resources.MCP_SETTINGS.diagram_types, **dict.fromkeys(samples)},
    )
    examples = json.loads(diagram_resources.get_diagram_examples())
    assert examples["design_venn"] == small
    assert (
        examples["design_high_level"]
        == "(large example: read uml://examples/design_high_level)"
    )
    single = json.loads(diagram_resources.get_example_for_type("design_high_level"))
    assert single["example"] == large


_LIGHT_ONLY = ("#4f5d75", "#bf4520", "#ececec", "#5a6580", "#2e5aa8")


@pytest.mark.parametrize("dtype", TYPES)
def test_dark_skin_recolours_every_example(dtype):
    example = RENDERER.diagram_types[dtype].example
    assert example
    night = theme.dark(example)
    parsed, errors = check(night)
    assert parsed and not errors
    lowered = night.lower()
    assert not [token for token in _LIGHT_ONLY if token in lowered]
    # Ink tints turn into paper tints; only light paper tints come back as ink.
    ink_tints = lowered.replace(" ", "").count("rgba(45,49,66,")
    assert ink_tints == example.replace(" ", "").count("rgba(245,245,245,")
    assert "#2d3142" in lowered or "#393e53" in lowered  # dark paper or paper-2
    # Text content (titles, labels) is never recoloured.
    light = check(example)[0]
    assert light and parsed.title == light.title


def test_dark_skin_covers_every_colour_the_examples_use():
    colour = re.compile(
        r"#[0-9a-f]{6}\b|#[0-9a-f]{3}\b|rgba?\((\d+),(\d+),(\d+)", re.IGNORECASE
    )
    unknown: set[str] = set()
    for dtype in TYPES:
        example = (RENDERER.diagram_types[dtype].example or "").replace(" ", "")
        for match in colour.finditer(example):
            token = match.group(0).lower()
            if match.group(1):
                rgb = tuple(int(part) for part in match.groups())
                if rgb not in theme.RGB:
                    unknown.add(token)
            elif token not in theme.HEX and token not in {"#fff", "#ffffff"}:
                unknown.add(token)
    # A newly vendored example with a new colour needs a dark value in theme.py.
    assert not unknown


def test_dark_skin_reads_white_by_role():
    svg = drawing(
        '<rect width="10" height="10" fill="#ffffff"/>'
        '<text x="1" y="9" fill="white">On ink</text>'
        "<style>.chip{fill:#fff}.label{fill:white;font:600 8px sans-serif}</style>"
        '<rect width="4" height="4" fill="rgba(191,69,32,0.08)" stroke="#bf4520"/>'
        '<use href="#fad" color="#2d3142"/>'
    )
    night = theme.dark(svg)
    assert '<rect width="10" height="10" fill="#393e53"/>' in night
    assert '<text x="1" y="9" fill="#2d3142">On ink</text>' in night
    assert ".chip{fill:#393e53}" in night
    assert ".label{fill:#2d3142;" in night
    assert 'fill="rgba(240,138,89,0.08)" stroke="#f08a59"' in night
    assert 'href="#fad" color="#f5f5f5"' in night
