"""The shared interactivity helper: pan/zoom, hide/collapse, hover, screenshot and exports."""

from __future__ import annotations

import base64
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from html import unescape
from pathlib import Path

import pytest

from mcp_core.plugins.architecture import EXAMPLE, ArchitectureRenderer
from mcp_core.plugins.interact import INTERACT_CSS, INTERACT_JS, ix_attrs, with_interact


def test_helper_assets_are_offline_and_script_safe():
    assert "</script" not in INTERACT_JS.lower()
    assert "http" not in INTERACT_JS.replace("http://www.w3.org/2000/svg", "")
    assert "@import" not in INTERACT_CSS and "url(" not in INTERACT_CSS
    # the saved-state tag is built from pieces, so the page's own source never matches it
    assert '<script type="application/json" id="ix-state">' not in INTERACT_JS
    assert with_interact("go()").endswith("\ngo()")


def test_ix_attrs_escapes_and_skips_empty():
    assert ix_attrs(node="a", cat="", label='x"<y', in_="g1 g2", from_="p") == (
        ' data-ix-node="a" data-ix-label="x&quot;&lt;y" data-ix-in="g1 g2" data-ix-from="p"'
    )


def test_architecture_page_is_csp_locked_and_marked_up():
    page = (
        ArchitectureRenderer().render("architecture", EXAMPLE, "html").content.decode()
    )
    found = re.search(r"<script>(.*?)</script>", page, re.DOTALL)
    assert found
    script = found.group(1)
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}'" in unescape(page)
    assert "default-src 'none'" in unescape(page)
    assert 'data-ix-node="api"' in page and 'data-ix-group="g0"' in page
    assert 'data-ix-from="user" data-ix-to="app"' in page
    # the React component keeps clean markup
    tsx = ArchitectureRenderer().render("architecture", EXAMPLE, "tsx").content.decode()
    assert "data-ix" not in tsx and "UmlInteract" not in tsx


# ----------------------------------------------------------------------------- browser

playwright = pytest.importorskip("playwright.sync_api")


def _svg_page() -> str:
    """A minimal SVG drawing marked up the way plugin pages mark theirs."""
    drawing = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 300" width="600" height="300">'
        f'<g{ix_attrs(group="cloud", label="Cloud")}><rect class="box" x="200" y="20" width="380" height="260"/></g>'
        f'<g{ix_attrs(node="web", cat="client", label="Web", info="browser")}><rect class="n" x="20" y="120" width="120" height="50"/><text x="80" y="150">Web</text></g>'
        f'<g{ix_attrs(node="api", cat="service", label="API", in_="cloud")}><rect class="n" x="240" y="120" width="120" height="50"/><text x="300" y="150">API</text></g>'
        f'<g{ix_attrs(node="db", cat="store", label="DB", in_="cloud")}><rect class="n" x="430" y="120" width="120" height="50"/><text x="490" y="150">DB</text></g>'
        f'<g{ix_attrs(from_="web", to="api", label="HTTPS")}><path class="e" d="M140 145 L240 145"/><text x="190" y="138">HTTPS</text></g>'
        f'<g{ix_attrs(from_="api", to="db", label="SQL")}><path class="e" d="M360 145 L430 145"/></g>'
        "</svg>"
    )
    css = (
        "html,body{height:100%;margin:0}body{display:flex;flex-direction:column;--ink:#123;--panel:#fff}"
        "main{flex:1;position:relative;overflow:hidden;background:#f4f6f8}"
        "#stage{position:absolute;left:0;top:0;transform-origin:0 0}"
        ".n{fill:var(--panel);stroke:#456}.box{fill:none;stroke:#89a}.e{stroke:#c33;stroke-width:2;fill:none}"
        "text{font:12px sans-serif;fill:var(--ink)}" + INTERACT_CSS
    )
    script = with_interact(
        "window.ix = UmlInteract.create({main: document.querySelector('main'),"
        " stage: document.getElementById('stage'), toolbar: document.getElementById('tools'),"
        " name: 'Tiny graph', cats: [{key: 'service', label: 'Services', color: '#c33'}]});"
    )
    return (
        "<!doctype html><html><head><title>Tiny graph</title>"
        f"<style>{css}</style></head><body><header><div id='tools'></div></header>"
        f"<main><div id='stage'>{drawing}</div></main><script>{script}</script></body></html>"
    )


def _open(pw, html: str, width: int = 1000, height: int = 640):
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": width, "height": height})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.set_content(html)
    return browser, page, errors


def _hidden(page, selector: str) -> bool:
    return "ix-hidden" in (page.get_attribute(selector, "class") or "")


def test_svg_page_pan_zoom_keys_and_fit():
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(pw, _svg_page())
        fitted = page.evaluate("ix.scale")
        page.click("#ix-zin")
        assert page.evaluate("ix.scale") == pytest.approx(fitted * 1.25)
        assert page.inner_text("#ix-zoomval") == f"{round(fitted * 125)}%"
        page.keyboard.press("-")
        page.keyboard.press("-")
        assert page.evaluate("ix.scale") < fitted
        page.keyboard.press("0")
        assert page.evaluate("ix.scale") == pytest.approx(fitted)
        assert page.evaluate("ix.fitted")
        # drag on empty canvas pans; the click after a drag is swallowed
        before = page.evaluate("ix.view().x")
        page.mouse.move(150, 500)
        page.mouse.down()
        page.mouse.move(250, 520, steps=5)
        page.mouse.up()
        assert page.evaluate("ix.view().x") == pytest.approx(before + 100, abs=2)
        assert not page.evaluate("ix.fitted")
        # wheel zooms around the pointer
        scale = page.evaluate("ix.scale")
        page.mouse.move(500, 300)
        page.mouse.wheel(0, -200)
        assert page.evaluate("ix.scale") > scale
        page.click("#ix-reset")
        assert page.evaluate("ix.fitted")
        assert not errors, errors
        browser.close()


def test_svg_page_legend_hides_items_without_dangling_edges():
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(pw, _svg_page())
        page.click("#ix-show summary")
        legend = page.locator('#ix-show button[data-ix-key="service"]')
        assert legend.get_attribute("aria-pressed") == "true"
        assert "Services" in legend.inner_text()
        legend.click()
        assert legend.get_attribute("aria-pressed") == "false"
        assert _hidden(page, '[data-ix-node="api"]')
        # both edges touching the hidden node go too, labels included
        assert _hidden(page, '[data-ix-from="web"]') and _hidden(
            page, '[data-ix-from="api"]'
        )
        assert not _hidden(page, '[data-ix-node="db"]')
        assert "1 off" in page.inner_text("#ix-show summary")
        page.click("#ix-showall")
        assert not _hidden(page, '[data-ix-node="api"]')
        assert legend.get_attribute("aria-pressed") == "true"
        assert not errors, errors
        browser.close()


def test_svg_page_collapse_group_and_restore():
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(pw, _svg_page())
        fold = page.locator('.ix-fold[data-ix-fold="cloud"]')
        assert fold.get_attribute("aria-expanded") == "true"
        fold.click()
        assert fold.get_attribute("aria-expanded") == "false"
        assert fold.locator("text").text_content() == "+2"
        assert _hidden(page, '[data-ix-node="api"]') and _hidden(
            page, '[data-ix-node="db"]'
        )
        assert _hidden(page, '[data-ix-from="web"]')
        assert not _hidden(page, '[data-ix-group="cloud"]')
        page.click("#ix-show summary")
        grp = page.locator('#ix-show button[data-ix-fold="cloud"]')
        assert grp.get_attribute("aria-expanded") == "false"
        grp.click()
        assert not _hidden(page, '[data-ix-node="db"]')
        assert not errors, errors
        browser.close()


def test_svg_page_hover_highlights_and_shows_a_tooltip():
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(pw, _svg_page())
        page.hover('[data-ix-node="api"] text')
        assert page.is_visible("#ix-tip")
        assert page.inner_text("#ix-tip b") == "API"
        rel = page.evaluate(
            "[...document.querySelectorAll('.ix-rel')].map(e => e.dataset.ixNode || e.dataset.ixFrom + '>' + e.dataset.ixTo)"
        )
        assert set(rel) >= {"api", "web", "db", "web>api", "api>db"}
        page.hover('[data-ix-from="web"] text')
        assert "Web → API" in page.inner_text("#ix-tip")
        page.mouse.move(5, 600)
        assert page.is_hidden("#ix-tip")
        page.keyboard.press("Escape")
        assert not errors, errors
        browser.close()


def test_svg_page_exports_screenshot_and_reopens_with_state():
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(pw, _svg_page())
        page.click('.ix-fold[data-ix-fold="cloud"]')
        svg = page.evaluate("ix.svgText()")
        tree = ET.fromstring(svg)
        assert "var(--" not in svg and "ix-fold" not in svg
        # hidden items are left out of the export
        assert "DB" not in "".join(tree.itertext())
        with page.expect_download() as dl:
            page.click("#ix-shot")
        assert dl.value.suggested_filename == "Tiny-graph-view.png"
        assert Path(dl.value.path()).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        with page.expect_download() as dl:
            page.click("#ix-export summary")
            page.click("#ix-png")
        assert dl.value.suggested_filename == "Tiny-graph.png"
        page.click("#ix-zin")
        exported = page.evaluate("ix.htmlText()")
        assert exported.count('id="ix-state"') == 1
        page.set_content(exported)
        # the reopened page keeps the collapse and zoom, and every control still works
        assert _hidden(page, '[data-ix-node="db"]')
        assert not page.evaluate("ix.fitted")
        page.click("#ix-show summary")
        page.click("#ix-showall")
        assert not _hidden(page, '[data-ix-node="db"]')
        page.hover('[data-ix-node="web"] text')
        assert page.inner_text("#ix-tip b") == "Web"
        again = page.evaluate("ix.htmlText()")
        assert again.count('id="ix-state"') == 1
        assert not errors, errors
        browser.close()


def test_architecture_page_controls_and_html_export():
    html = (
        ArchitectureRenderer().render("architecture", EXAMPLE, "html").content.decode()
    )
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(pw, html)
        for control in ("#ix-zin", "#ix-zout", "#ix-fit", "#ix-reset", "#ix-shot"):
            assert page.is_visible(control)
        page.hover('[data-ix-node="api"]')
        assert page.inner_text("#ix-tip b") == "API"
        page.click("#ix-show summary")
        page.click('#ix-show button[data-ix-key="backend"]')
        assert _hidden(page, '[data-ix-node="api"]')
        assert _hidden(page, '[data-ix-from="app"][data-ix-to="api"]')
        page.click("#ix-showall")
        page.click('button.ix-fold[data-ix-fold="g0"]')
        assert _hidden(page, '[data-ix-node="app"]')
        assert _hidden(page, '[data-ix-from="user"]')
        svg = page.evaluate("__ix.svgText()")
        assert svg.startswith("<svg") and "foreignObject" in svg
        with page.expect_download() as dl:
            page.click("#ix-shot")
        assert Path(dl.value.path()).read_bytes()[:4] == b"\x89PNG"
        exported = page.evaluate("__ix.htmlText()")
        page.set_content(exported)
        assert _hidden(page, '[data-ix-node="app"]')
        page.click('button.ix-fold[data-ix-fold="g0"]')
        assert not _hidden(page, '[data-ix-node="app"]')
        assert not errors, errors
        browser.close()


def test_page_inside_a_frame_hands_exports_to_the_host():
    html = (
        ArchitectureRenderer().render("architecture", EXAMPLE, "html").content.decode()
    )
    host = (
        "<!doctype html><body style='margin:0'><iframe id='f' sandbox='allow-scripts' style='width:900px;height:560px;border:0'></iframe>"
        "<script>window.got=[];addEventListener('message',e=>{window.got.push(e.data);"
        "if(e.data.type==='uml-mcp/plugin-ready'){f.contentWindow.postMessage({type:'uml-mcp/plugin-bridge-ready'},'*');"
        "['svg','png','html','view'].forEach(x=>f.contentWindow.postMessage({type:'uml-mcp/plugin-export',format:x},'*'));}});"
        "document.getElementById('f').srcdoc="
        + json.dumps(html).replace("</", "<\\/")
        + ";</script></body>"
    )
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(pw, host, 940, 600)
        page.wait_for_function(
            "window.got.filter(m => m.type === 'uml-mcp/plugin-download').length >= 4",
            timeout=8000,
        )
        got = [
            m
            for m in page.evaluate("window.got")
            if m["type"] == "uml-mcp/plugin-download"
        ]
        names = {m["filename"]: m for m in got}
        assert set(names) == {
            "Application-architecture.svg",
            "Application-architecture.png",
            "Application-architecture.html",
            "Application-architecture-view.png",
        }
        assert base64.b64decode(
            names["Application-architecture.svg"]["blob"]
        ).startswith(b"<svg")
        assert base64.b64decode(
            names["Application-architecture-view.png"]["blob"]
        ).startswith(b"\x89PNG")
        assert b"ix-state" in base64.b64decode(
            names["Application-architecture.html"]["blob"]
        )
        frame = page.frame_locator("#f")
        assert frame.locator("html").get_attribute("data-embedded") == "1"
        assert not errors, errors
        browser.close()


def test_hiding_a_group_category_hides_nested_groups_and_members():
    drawing = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200">'
        f'<g{ix_attrs(group="outer", cat="zone", label="Outer")}><rect x="0" y="0" width="400" height="200"/></g>'
        f'<g{ix_attrs(group="inner", in_="outer", label="Inner")}><rect x="20" y="20" width="200" height="120"/></g>'
        f'<g{ix_attrs(node="a", in_="inner", label="A")}><rect x="40" y="40" width="40" height="30"/></g>'
        f'<g{ix_attrs(node="b", label="B")}><rect x="300" y="40" width="40" height="30"/></g>'
        f'<g{ix_attrs(from_="a", to="b")}><path d="M80 55 L300 55" stroke="#000"/></g></svg>'
    )
    html = (
        f"<!doctype html><html><head><style>main{{position:relative;height:400px}}#stage{{position:absolute}}{INTERACT_CSS}</style>"
        f"</head><body><main><div id='stage'>{drawing}</div></main><script>"
        + with_interact(
            "window.ix = UmlInteract.create({stage: document.getElementById('stage')});"
        )
        + "</script></body></html>"
    )
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(pw, html)
        page.evaluate("ix.toggleCat('zone')")
        assert _hidden(page, '[data-ix-group="outer"]')
        assert _hidden(page, '[data-ix-group="inner"]')
        assert _hidden(page, '[data-ix-node="a"]') and _hidden(
            page, '[data-ix-from="a"]'
        )
        assert not _hidden(page, '[data-ix-node="b"]')
        assert not errors, errors
        browser.close()


def _options_page(options: str, drawings: str | None = None) -> str:
    one = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 1600" width="400" height="1600">'
        f'<g{ix_attrs(group="g", label="G")}><rect class="box" x="0" y="0" width="300" height="200"/>'
        '<text class="name" x="10" y="20">G</text></g>'
        f'<g{ix_attrs(node="a", in_="g", label="A")}><rect x="40" y="60" width="60" height="40"/></g>'
        f'<g{ix_attrs(node="b", label="B")}><rect x="320" y="1500" width="60" height="40"/></g>'
        f'<g{ix_attrs(from_="a", to="b")}><path d="M100 80 L320 1520" stroke="#000"/></g></svg>'
    )
    return (
        "<!doctype html><html><head><style>html,body{height:100%;margin:0}"
        "main{position:relative;height:100%;overflow:hidden}#stage{position:absolute;left:0;top:0;"
        f"transform-origin:0 0}}{INTERACT_CSS}</style></head><body><main><div id='stage'>"
        f"{drawings or one}</div></main><script>"
        + with_interact(
            "window.ix = UmlInteract.create({stage: document.getElementById('stage'), "
            + options
            + "});"
        )
        + "</script></body></html>"
    )


def _fold_transform(page) -> str:
    return page.get_attribute(".ix-fold", "transform") or ""


def _fold_x(transform: str) -> float:
    found = re.search(r"translate\(([\d.]+)", transform)
    assert found, transform
    return float(found.group(1))


def test_fold_hook_places_buttons_and_they_grow_when_zoomed_out():
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(
            pw,
            _options_page(
                "foldAt: function (el, bb) { var n = el.querySelector('.name').getBBox();"
                " return {x: n.x + n.width + 6, y: n.y}; }, maxFit: 1"
            ),
            1000,
            700,
        )
        transform = _fold_transform(page)
        # fitted height-wise, the 1600-unit drawing is zoomed out: the button grows
        assert "scale(" in transform
        x = _fold_x(transform)
        assert 15 < x < 40  # after the group's name, not at the top-right corner
        page.evaluate("ix.setView({k: 1, x: 0, y: 0})")
        assert "scale(" not in _fold_transform(page)
        # a page that resizes a group asks for the buttons to be placed again
        page.evaluate(
            "document.querySelector('.name').setAttribute('x', '100'); ix.placeFolds()"
        )
        x2 = _fold_x(_fold_transform(page))
        assert x2 > x + 50
        assert not errors, errors
        browser.close()


def test_fit_by_width_starts_a_tall_drawing_at_the_top():
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(
            pw, _options_page("fitMode: 'width', maxFit: 4"), 800, 500
        )
        view = page.evaluate("ix.view()")
        assert view["k"] == pytest.approx((800 - 32) / 400, rel=0.01)
        assert view["y"] == pytest.approx(16)
        assert not errors, errors
        browser.close()


def test_set_scope_moves_hide_hover_and_folds_to_another_drawing():
    two = (
        '<svg id="v1" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200" width="300" height="200">'
        f'<g{ix_attrs(node="x", cat="k1", label="X")}><rect x="10" y="10" width="80" height="40"/></g></svg>'
        '<svg id="v2" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200" width="300" height="200">'
        f'<g{ix_attrs(group="grp", label="Grp")}><rect x="0" y="0" width="200" height="150"/></g>'
        f'<g{ix_attrs(node="y", cat="k2", in_="grp", label="Y")}><rect x="20" y="60" width="80" height="40"/></g></svg>'
    )
    with playwright.sync_playwright() as pw:
        browser, page, errors = _open(
            pw,
            _options_page(
                "content: function () { return document.getElementById('v1'); },"
                " scope: document.getElementById('v1')",
                two,
            ),
        )
        assert page.evaluate("ix.cats.map(c => c.key)") == ["k1"]
        page.evaluate("ix.toggleCat('k1')")
        assert _hidden(page, '[data-ix-node="x"]')
        page.evaluate("ix.setScope(document.getElementById('v2'))")
        assert page.evaluate("ix.cats.map(c => c.key)") == ["k2"]
        assert not _hidden(page, '[data-ix-node="x"]')  # the old drawing is left clean
        assert page.locator("#v2 .ix-fold").count() == 1
        page.click("#v2 .ix-fold")
        assert _hidden(page, '[data-ix-node="y"]')
        page.click("#v2 .ix-fold")
        page.hover('[data-ix-node="y"] rect')
        assert page.inner_text("#ix-tip b") == "Y"
        page.evaluate("ix.pauseHover(true)")
        page.mouse.move(5, 5)
        page.hover('[data-ix-node="y"] rect')
        assert page.is_hidden("#ix-tip")
        assert not errors, errors
        browser.close()
