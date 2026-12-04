"""Archify presets, legend, header, tags, the sequence type and the page's interactions."""

from __future__ import annotations

import base64
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

PLUGINS = Path(__file__).resolve().parents[1] / "examples/plugins"
for name in ("uml-mcp-plugin-stack-diagram", "uml-mcp-plugin-archify"):
    path = str(PLUGINS / name / "src")
    if path not in sys.path:
        sys.path.insert(0, path)

from uml_mcp_plugin_archify import ArchifyRenderer
from uml_mcp_plugin_archify.samples import (
    ARCHITECTURE,
    SEQUENCE,
    SEQUENCE_TEMPLATE,
    WORKFLOW_TEMPLATE,
)


def variant(base: str, **changes) -> str:
    return json.dumps({**json.loads(base), **changes})


def static(source: str, dtype: str = "archify_architecture", **changes) -> str:
    out = ArchifyRenderer().render(dtype, variant(source, **changes), "svg")
    return out.content.decode()


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_presets_change_the_static_output(theme):
    classic = static(ARCHITECTURE, preset="classic", theme=theme)
    blueprint = static(ARCHITECTURE, preset="blueprint", theme=theme)
    flow = static(ARCHITECTURE, preset="flow", theme=theme)
    for svg in (classic, blueprint, flow):
        ET.fromstring(svg)
    assert ".bracket{display:none}" in classic
    assert ".bracket{display:inline}" in blueprint
    assert ".gbox{stroke-dasharray:12 3 2 3}" in blueprint
    assert ".glow{opacity:.16}" in flow and ".glow{opacity:0}" in classic
    assert "BLUEPRINT" in blueprint


def test_unknown_preset_is_rejected():
    errors = ArchifyRenderer().validate(
        "archify_architecture", variant(ARCHITECTURE, preset="neon")
    )
    assert errors and "preset must be one of" in errors[0]


def test_legend_counts_nodes_per_group_style_and_header_shows_subtitle():
    svg = static(ARCHITECTURE)
    assert "Legend" in svg and "Backend" in svg and "Database" in svg
    assert 'class="badge-n"' in svg and ">3</text>" in svg  # three backend services
    assert "Auth, API, bus and data, grouped by ownership" in svg
    assert "Legend" not in static(WORKFLOW_TEMPLATE)  # no groups, nothing to list


def test_tag_line_is_drawn_and_limited():
    source = json.dumps(
        {"nodes": [{"id": "a", "name": "A", "role": "r", "tag": "app team"}]}
    )
    assert ">app team<" in static(source)
    too_long = json.dumps({"nodes": [{"id": "a", "tag": "x" * 40}]})
    assert "tag" in ArchifyRenderer().validate("archify_architecture", too_long)[0]


def test_every_preset_is_scoped_in_the_page_and_theme_defaults_to_auto():
    renderer = ArchifyRenderer()
    page = renderer.render(
        "archify_architecture", ARCHITECTURE, "html"
    ).content.decode()
    for name in ("classic", "blueprint", "flow"):
        assert f':root[data-preset="{name}"] .gbox' in page
        assert f'<option value="{name}"' in page
    assert 'data-auto="1"' in page
    bare = json.dumps({"nodes": [{"id": "a"}]})
    assert (
        'data-auto="1"'
        in renderer.render("archify_architecture", bare, "html").content.decode()
    )


def test_sequence_renders_participants_messages_and_replies():
    renderer = ArchifyRenderer()
    for template in (SEQUENCE, SEQUENCE_TEMPLATE):
        ET.fromstring(renderer.render("archify_sequence", template, "svg").content)
    svg = static(SEQUENCE, "archify_sequence")
    assert svg.count('class="node"') == 5 and svg.count('class="edge"') == 10
    assert "e-dash" in svg  # replies are dashed
    assert "v26" in svg  # the self message loops back
    assert "indexed by account" in svg
    assert 'class="life"' in svg


@pytest.mark.parametrize(
    ("source", "message"),
    [
        ("nope", "must be JSON"),
        (json.dumps({"participants": [{"id": "a"}], "messages": []}), "at least two"),
        (
            json.dumps({"participants": [{"id": "a"}, {"id": "a"}], "messages": []}),
            "duplicate",
        ),
        (
            json.dumps({"participants": [{"id": "a"}, {"id": "b"}], "messages": []}),
            "non-empty",
        ),
        (
            json.dumps(
                {
                    "participants": [{"id": "a"}, {"id": "b"}],
                    "messages": [{"from": "a", "to": "zz", "label": "x"}],
                }
            ),
            "unknown participant",
        ),
        (
            json.dumps(
                {
                    "participants": [{"id": "a"}, {"id": "b"}],
                    "messages": [{"from": "a", "to": "b", "style": "wavy"}],
                }
            ),
            "style",
        ),
    ],
)
def test_invalid_sequences(source, message):
    errors = ArchifyRenderer().validate("archify_sequence", source)
    assert errors and message in errors[0]


def _rect(x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
    return (x, y, w, h)


def _hits(a, b) -> bool:
    return (
        a[0] < b[0] + b[2]
        and b[0] < a[0] + a[2]
        and a[1] < b[1] + b[3]
        and b[1] < a[1] + a[3]
    )


@pytest.mark.parametrize("source", [SEQUENCE, SEQUENCE_TEMPLATE])
def test_sequence_labels_never_overlap_cards_messages_or_labels(source):
    """Labels and notes, read back from the static SVG, against cards and message lines."""
    svg = static(source, "archify_sequence", autonumber=True)
    cards = [
        _rect(float(x), float(y), float(w), float(h))
        for x, y, w, h in re.findall(
            r'class="card t-\w+" x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"',
            svg,
        )
    ]
    assert cards
    lines = []
    for d in re.findall(r'class="line [^"]*" d="([^"]+)"', svg):
        if m := re.fullmatch(r"M(-?[\d.]+) (-?[\d.]+)H(-?[\d.]+)", d):
            x1, y, x2 = map(float, m.groups())
            lines.append(_rect(min(x1, x2), y - 0.75, abs(x2 - x1), 1.5))
        else:  # a self message: out 44, down 26, back 40
            m = re.fullmatch(r"M(-?[\d.]+) (-?[\d.]+)h44v26h-40", d)
            assert m, d
            x, y = map(float, m.groups())
            lines.append(_rect(x, y - 0.75, 44, 1.5))
            lines.append(_rect(x + 43.25, y, 1.5, 26))
            lines.append(_rect(x + 4, y + 25.25, 40, 1.5))
    texts = []
    for cls, x, y, anchor, text in re.findall(
        r'<text class="(elabel[^"]*|note)" x="([\d.]+)" y="([\d.]+)" text-anchor="(\w+)">([^<]*)</text>',
        svg,
    ):
        size = 6.8 if "elabel" in cls else 6.4
        w = len(text) * size + 6
        left = float(x) - (w / 2 if anchor == "middle" else 3)
        texts.append((cls, text, _rect(left, float(y) - 11, w, 15)))
    # every message has its label read back
    assert sum("elabel" in t[0] for t in texts) == svg.count('class="edge"')
    texts = [(text, box) for _cls, text, box in texts]
    for i, (text, box) in enumerate(texts):
        for card in cards:
            assert not _hits(box, card), f"{text!r} covers a participant"
        for line in lines:
            assert not _hits(box, line), f"{text!r} crosses a message"
        for other, other_box in texts[i + 1 :]:
            assert not _hits(box, other_box), f"{text!r} covers {other!r}"


playwright = pytest.importorskip("playwright.sync_api")


def _open(dtype: str, source: str, pw):
    page = pw.chromium.launch().new_page(viewport={"width": 1300, "height": 760})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    html = ArchifyRenderer().render(dtype, source, "html").content.decode()
    page.set_content(html)
    return page, errors


def test_page_focus_path_live_preset_and_escape():
    with playwright.sync_playwright() as pw:
        page, errors = _open("archify_architecture", ARCHITECTURE, pw)

        def dimmed() -> int:
            return page.evaluate("document.querySelectorAll('.node.dim').length")

        assert dimmed() == 0
        # click a node: the rest dims and the detail panel opens with reach counts
        box = page.locator("#node-web").bounding_box()
        page.mouse.click(box["x"] + 20, box["y"] + 20)
        assert page.evaluate("window.__diagram.selected") == "web"
        assert dimmed() > 0 and page.locator("#passport").is_visible()
        assert "Web App" in page.inner_text("#passport")
        assert "downstream" in page.inner_text("#passport").lower()
        # shift+click another node: the shortest path replaces the focus
        target = page.locator("#node-pg").bounding_box()
        page.keyboard.down("Shift")
        page.mouse.click(target["x"] + 20, target["y"] + 20)
        page.keyboard.up("Shift")
        panel = page.inner_text("#passport")
        assert "shortest path · 3 steps" in panel.lower()
        steps = page.locator("#passport ol.steps .chip").all_inner_texts()
        assert steps == ["Web App", "API Service", "User Service", "PostgreSQL"]
        assert "→ HTTPS" in panel  # each step names the edge it follows
        # the path itself is highlighted: its nodes and edges, nothing else
        on_nodes = page.evaluate(
            "[...document.querySelectorAll('.node.on')].map(n => n.dataset.id)"
        )
        assert on_nodes == ["web", "api", "users", "pg"]
        assert page.evaluate("document.querySelectorAll('.edge.on').length") == 3
        # the panel docks on the right and the diagram is re-fitted beside it
        panel_box = page.locator("#passport").bounding_box()
        svg_box = page.locator("svg.diagram").bounding_box()
        assert svg_box["x"] + svg_box["width"] <= panel_box["x"] + 1
        # Esc clears everything
        page.keyboard.press("Escape")
        assert dimmed() == 0 and not page.locator("#passport").is_visible()
        assert page.evaluate("document.querySelectorAll('.on').length") == 0
        # Live animates the edges; the preset picker switches the look
        page.click("#live")
        assert page.evaluate(
            "document.getElementById('stage').classList.contains('live')"
        )
        page.select_option("#preset", "blueprint")
        assert page.evaluate("document.documentElement.dataset.preset") == "blueprint"
        assert (
            page.evaluate(
                "getComputedStyle(document.querySelector('.bracket')).display"
            )
            == "inline"
        )
        page.select_option("#preset", "classic")
        assert (
            page.evaluate(
                "getComputedStyle(document.querySelector('.bracket')).display"
            )
            == "none"
        )
        assert not errors


def test_sequence_page_focus_and_trace():
    with playwright.sync_playwright() as pw:
        page, errors = _open("archify_sequence", SEQUENCE, pw)
        page.evaluate("window.__diagram.focus('cache')")
        assert "Redis" in page.inner_text("#passport")
        assert "participant" in page.inner_text("#passport").lower()
        page.evaluate("window.__diagram.trace('web', 'db')")
        steps = page.locator("#passport ol.steps .chip").all_inner_texts()
        assert steps == ["Web App", "API", "Postgres"]
        assert "→ GET /dashboard" in page.inner_text("#passport")
        assert not errors


def test_both_themes_paint_the_svg_in_the_page():
    with playwright.sync_playwright() as pw:
        page, errors = _open(
            "archify_architecture", variant(ARCHITECTURE, theme="dark"), pw
        )
        dark = page.evaluate("getComputedStyle(document.querySelector('svg .bg')).fill")
        page.click("#theme")
        light = page.evaluate(
            "getComputedStyle(document.querySelector('svg .bg')).fill"
        )
        assert dark != light and not errors


def _hidden(page, selector: str) -> bool:
    return page.evaluate(
        "s => [...document.querySelectorAll(s)].every(e => e.classList.contains('ix-hidden'))",
        selector,
    )


def test_on_page_legend_toggles_group_styles():
    with playwright.sync_playwright() as pw:
        page, errors = _open("archify_architecture", ARCHITECTURE, pw)
        entry = page.locator('.legend-entry[data-key="backend"]')
        assert entry.get_attribute("aria-pressed") == "true"
        entry.click()
        assert entry.get_attribute("aria-pressed") == "false"
        assert _hidden(page, '[data-ix-node="api"]')
        assert _hidden(page, '[data-ix-group="be"]')
        assert _hidden(page, '[data-ix-from="web"][data-ix-to="api"]')
        assert not _hidden(page, '[data-ix-node="web"]')
        assert page.evaluate("window.__diagram.selected") is None  # not a node click
        # the Show menu row for the same style follows the on-page legend
        page.click("#ix-show summary")
        row = page.locator('#ix-show button[data-ix-key="backend"]')
        assert row.get_attribute("aria-pressed") == "false"
        assert "Backend" in row.inner_text()
        page.keyboard.press("Escape")
        entry.press("Enter")
        assert not _hidden(page, '[data-ix-node="api"]')
        # collapse a group: its members and their edges go, the box stays
        page.click('.ix-fold[data-ix-fold="be"]')
        assert _hidden(page, '[data-ix-node="users"]')
        assert _hidden(page, '[data-ix-from="web"][data-ix-to="api"]')
        assert not _hidden(page, '[data-ix-group="be"]')
        page.click("#ix-reset")
        assert not _hidden(page, '[data-ix-node="users"]')
        assert not errors


def test_page_html_export_keeps_preset_and_reopens_interactive():
    with playwright.sync_playwright() as pw:
        page, errors = _open("archify_architecture", ARCHITECTURE, pw)
        page.select_option("#preset", "blueprint")
        page.click('.legend-entry[data-key="database"]')
        exported = page.evaluate("__ix.htmlText()")
        page.set_content(exported)
        assert page.evaluate("document.documentElement.dataset.preset") == "blueprint"
        assert page.input_value("#preset") == "blueprint"
        assert (
            page.get_attribute('.legend-entry[data-key="database"]', "aria-pressed")
            == "false"
        )
        assert _hidden(page, '[data-ix-node="pg"]')
        page.click('.legend-entry[data-key="database"]')
        assert not _hidden(page, '[data-ix-node="pg"]')
        box = page.locator("#node-web").bounding_box()
        page.mouse.click(box["x"] + 20, box["y"] + 20)
        assert page.evaluate("window.__diagram.selected") == "web"
        assert not errors


def test_sequence_page_hides_replies_hovers_and_exports():
    with playwright.sync_playwright() as pw:
        page, errors = _open("archify_sequence", SEQUENCE, pw)
        assert page.locator(".ix-fold").count() == 0  # no groups, nothing to collapse
        page.click("#ix-show summary")
        replies = page.locator('#ix-show button[data-ix-key="reply"]')
        assert "Replies" in replies.inner_text()
        replies.click()
        assert _hidden(page, '[data-ix-cat="reply"]')
        assert not _hidden(page, '[data-ix-cat="call"]')
        page.click("#ix-showall")
        page.keyboard.press("Escape")
        # hovering a participant's lifeline lights up its card and its messages
        # (a vertical line has no width, so Playwright's hover() calls it invisible)
        x, y = page.evaluate(
            "s => { const r = document.querySelector(s).getBoundingClientRect();"
            " return [r.x + r.width / 2, r.y + r.height * 0.8]; }",
            '[data-ix-node="cache"] line.hit',
        )
        page.mouse.move(x + 3, y)
        assert page.inner_text("#ix-tip b") == "Redis"
        rel = page.evaluate(
            "[...document.querySelectorAll('.ix-rel')].map(e => e.dataset.ixNode || e.dataset.ixFrom + '>' + e.dataset.ixTo)"
        )
        assert "api>cache" in rel and "cache" in rel
        svg = page.evaluate("__ix.svgText()")
        assert ET.fromstring(svg).tag.endswith("svg")
        with page.expect_download() as dl:
            page.click("#ix-shot")
        assert Path(dl.value.path()).read_bytes()[:4] == b"\x89PNG"
        assert not errors


def test_sequence_page_in_a_frame_hands_exports_to_the_host():
    html = (
        ArchifyRenderer().render("archify_sequence", SEQUENCE, "html").content.decode()
    )
    host = (
        "<!doctype html><body style='margin:0'><iframe id='f' sandbox='allow-scripts' style='width:1000px;height:600px;border:0'></iframe>"
        "<script>window.got=[];addEventListener('message',e=>{window.got.push(e.data);"
        "if(e.data.type==='uml-mcp/plugin-ready'){f.contentWindow.postMessage({type:'uml-mcp/plugin-bridge-ready'},'*');"
        "['svg','html'].forEach(x=>f.contentWindow.postMessage({type:'uml-mcp/plugin-export',format:x},'*'));}});"
        "document.getElementById('f').srcdoc="
        + json.dumps(html).replace("</", "<\\/")
        + ";</script></body>"
    )
    with playwright.sync_playwright() as pw:
        page = pw.chromium.launch().new_page(viewport={"width": 1040, "height": 640})
        page.set_content(host)
        page.wait_for_function(
            "window.got.filter(m => m.type === 'uml-mcp/plugin-download').length >= 2",
            timeout=10000,
        )
        got = [
            m
            for m in page.evaluate("window.got")
            if m["type"] == "uml-mcp/plugin-download"
        ]
        blobs = {
            m["filename"].rsplit(".", 1)[1]: base64.b64decode(m["blob"]) for m in got
        }
        assert blobs["svg"].startswith(b"<svg") and b"ix-state" in blobs["html"]
