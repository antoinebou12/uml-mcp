"""The agent-trace page in a real browser, including the 560x430 MCP App frame.

Skipped when Playwright or a Chromium build is not available (plain CI runners); run
locally with ``uv sync --all-groups``. Set ``PLAYWRIGHT_CHROMIUM`` to use a specific binary.
"""

from __future__ import annotations

import base64
import glob
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for _name in ("trace", "d3"):
    _src = str(ROOT / "examples" / "plugins" / f"uml-mcp-plugin-{_name}" / "src")
    if _src not in sys.path:
        sys.path.insert(0, _src)

from uml_mcp_plugin_trace import OTEL_EXAMPLE, TraceRenderer
from uml_mcp_plugin_trace.samples import EXAMPLE

sync_api = pytest.importorskip("playwright.sync_api")

EVIL = '<img src=x onerror="window.pwned=1"><b>bold</b>'


def _chromium_path() -> str | None:
    explicit = os.environ.get("PLAYWRIGHT_CHROMIUM")
    if explicit:
        return explicit
    found = sorted(glob.glob("/opt/pw-browsers/chromium-*/chrome-linux/chrome"))
    return found[-1] if found else None


@pytest.fixture(scope="module")
def browser():
    with sync_api.sync_playwright() as pw:
        try:
            b = pw.chromium.launch(executable_path=_chromium_path())
        except Exception as exc:  # noqa: BLE001 - no browser on this machine
            pytest.skip(f"Chromium not available: {exc}")
        yield b
        b.close()


def _source(**changes) -> str:
    data = json.loads(EXAMPLE)
    data.update(changes)
    return json.dumps(data)


@pytest.fixture
def open_page(browser, tmp_path):
    contexts = []

    def run(
        source: str = EXAMPLE,
        *,
        width: int = 1200,
        height: int = 800,
        scheme: str = "dark",
    ):
        path = tmp_path / f"trace-{len(contexts)}.html"
        path.write_bytes(TraceRenderer().render("agent_trace", source, "html").content)
        context = browser.new_context(
            viewport={"width": width, "height": height},
            color_scheme=scheme,
            accept_downloads=True,
        )
        contexts.append(context)
        page = context.new_page()
        page.errors = []  # type: ignore[attr-defined]
        page.on("pageerror", lambda exc: page.errors.append(str(exc)))  # type: ignore[attr-defined]
        page.on(
            "console",
            lambda msg: page.errors.append(msg.text) if msg.type == "error" else None,  # type: ignore[attr-defined]
        )
        page.goto(path.as_uri())
        page.locator("body[data-ready]").wait_for(state="attached")
        return page

    yield run
    for context in contexts:
        context.close()


def visible_rows(page, view: str = "waterfall") -> list[str]:
    return page.evaluate(
        f"[...document.querySelectorAll('#{view} g.row:not(.gone), #{view} g.msg:not(.gone)')].map(g => g.dataset.id)"
    )


def test_page_opens_clean_and_fitted_in_the_chat_frame(open_page):
    page = open_page(width=560, height=430)
    assert page.errors == []
    zoom = page.evaluate("__trace.zoom")
    assert 0.3 < zoom < 1
    box = page.locator("#waterfall").bounding_box()
    main = page.locator("main").bounding_box()
    assert (
        box["x"] >= main["x"] - 1
        and box["x"] + box["width"] <= main["x"] + main["width"] + 1
    )
    # nothing in the toolbar pushes the page sideways
    assert page.evaluate("document.documentElement.scrollWidth") <= 560
    for control in (
        "#v-waterfall",
        "#v-flow",
        "#crit",
        "#collapse",
        "#theme",
        "#ix-zin",
        "#ix-fit",
        "#ix-reset",
        "#ix-show summary",
        "#ix-shot",
        "#ix-export summary",
    ):
        b = page.locator(control).bounding_box()
        assert b and b["x"] + b["width"] <= 560 and b["y"] + b["height"] <= 430, control


def test_clicking_a_step_opens_its_card_with_docs_and_documents(open_page):
    page = open_page(width=560, height=430)
    page.locator('#waterfall g.row[data-id="search"] .bar').click()
    card = page.locator("#card")
    assert card.is_visible()
    assert page.locator("#c-title").text_content() == "Search policy docs"
    assert "elasticsearch" in page.locator("#c-sub").text_content()
    docs = page.locator("#c-docs")
    assert docs.is_visible()
    b = docs.bounding_box()
    assert b["y"] + b["height"] <= 430  # visible without scrolling the card
    assert page.locator("#card .doc").count() == 3
    assert page.locator("#card .doc .score").first.text_content() == "0.91"
    assert page.evaluate("__trace.selected") == "search"
    assert page.locator('#waterfall g.row.sel[data-id="search"]').count() == 1
    page.keyboard.press("Escape")
    assert card.is_hidden()


def test_long_text_is_folded_and_markup_stays_text(open_page):
    data = json.loads(EXAMPLE)
    data["steps"][1]["name"] = EVIL
    data["steps"][1]["input"] = EVIL + " " + "word " * 120
    page = open_page(json.dumps(data))
    page.evaluate("__trace.select('ask')")
    assert page.locator("#c-title").text_content() == EVIL
    assert page.locator("#card img, #card b:not(.stats b)").count() == 0
    pre = page.locator("#card pre").first
    assert len(pre.text_content()) <= 282
    more = page.locator("#card .more")
    assert more.text_content().startswith("Show all (")
    more.click()
    assert pre.text_content().startswith(EVIL) and len(pre.text_content()) > 500
    assert more.get_attribute("aria-expanded") == "true"
    assert page.evaluate("window.pwned") is None


def test_hover_shows_timing_tokens_and_lights_up_the_family(open_page):
    page = open_page()
    page.locator('#waterfall g.row[data-id="answer"] .bar').hover()
    tip = page.locator("#ix-tip")
    assert tip.is_visible()
    assert page.locator("#ix-tip b").text_content() == "Compose the answer"
    text = tip.text_content()
    assert "2.14 s → 4.12 s · 1.98 s" in text and "LLM call · ok" in text
    assert "Tokens 2.3k in · 186 out · 1.0k cached" in text and "$0.0061" in text
    lit = page.evaluate(
        "[...document.querySelectorAll('#waterfall g.row.ix-rel')].map(g => g.dataset.id)"
    )
    assert set(lit) == {"answer", "agent"}  # the step and its parent
    # the parent lights up every step inside it
    page.locator('#waterfall g.row[data-id="agent"] .bar').hover()
    lit = page.evaluate(
        "[...document.querySelectorAll('#waterfall g.row.ix-rel')].map(g => g.dataset.id)"
    )
    assert len(lit) == 10
    page.locator('#waterfall g.row[data-id="lookup"] .bar').hover()
    assert (
        "error" in tip.text_content() and "Connection timed out" in tip.text_content()
    )
    page.wait_for_timeout(200)
    dim = page.evaluate(
        "getComputedStyle(document.querySelector('#waterfall g.row[data-id=refund]')).opacity"
    )
    assert float(dim) < 0.5
    page.mouse.move(5, 795)
    assert tip.is_hidden()
    assert page.errors == []


def test_legend_and_show_menu_hide_step_kinds_and_close_the_gaps(open_page):
    page = open_page()
    height = page.evaluate(
        "document.getElementById('waterfall').viewBox.baseVal.height"
    )
    legend = page.locator('#waterfall .legend .lg[data-kind="tool"]')
    assert legend.get_attribute("aria-pressed") == "true"
    legend.click()
    assert legend.get_attribute("aria-pressed") == "false"
    rows = visible_rows(page)
    assert "refund" not in rows and "lookup" not in rows and "search" in rows
    assert "refund" not in visible_rows(page, "flow")
    assert (
        page.evaluate("document.getElementById('waterfall').viewBox.baseVal.height")
        == height - 3 * 30
    )
    page.click("#ix-show summary")
    menu = page.locator('#ix-show button[data-ix-key="tool"]')
    assert menu.get_attribute("aria-pressed") == "false"
    assert "Tool call" in menu.text_content()
    page.locator('#ix-show button[data-ix-key="llm"]').click()
    assert "answer" not in visible_rows(page)
    assert "2 off" in page.locator("#ix-show summary").text_content()
    page.click("#ix-showall")
    assert (
        len(visible_rows(page)) == 10 and legend.get_attribute("aria-pressed") == "true"
    )
    assert page.errors == []


def test_flow_view_and_its_steps(open_page):
    page = open_page(width=560, height=430)
    page.click("#v-flow")
    assert page.evaluate("__trace.view") == "flow"
    assert page.locator("#flow").is_visible() and page.locator("#waterfall").is_hidden()
    assert page.locator("#v-flow").get_attribute("aria-pressed") == "true"
    assert len(visible_rows(page, "flow")) == 9
    lanes = page.locator("#flow .lane").all_text_contents()
    assert lanes[0] == "User" and "Support agent" in lanes[1]
    page.locator('#flow g.msg[data-id="refund"] text.t-msg').click()
    assert page.locator("#c-title").text_content() == "calculate_refund"
    page.click("#v-waterfall")
    assert page.locator("#waterfall").is_visible() and page.locator("#flow").is_hidden()


def _nested() -> str:
    def s(id, start, end, **kw):
        return {
            "id": id,
            "kind": "tool",
            "name": id,
            "start_ms": start,
            "end_ms": end,
            **kw,
        }

    return json.dumps(
        {
            "title": "Planner and researchers",
            "steps": [
                s("planner", 0, 1000, kind="subagent"),
                s("r1", 0, 400, kind="subagent", parent="planner"),
                s("r1-search", 0, 300, kind="retrieval", parent="r1"),
                s("r2", 0, 900, kind="subagent", parent="planner"),
                s(
                    "r2-llm",
                    10,
                    880,
                    kind="llm",
                    parent="r2",
                    model="claude-sonnet-5-5",
                ),
                s("final", 900, 1000, kind="reply", parent="planner"),
            ],
        }
    )


def test_carets_and_collapse_fold_sub_agents(open_page):
    page = open_page(_nested())
    assert len(visible_rows(page)) == 6
    height = page.evaluate(
        "document.getElementById('waterfall').viewBox.baseVal.height"
    )
    page.locator('#waterfall g.row[data-id="r2"] .caret').click()
    assert visible_rows(page) == ["planner", "r1", "r1-search", "r2", "final"]
    assert (
        page.locator('#waterfall g.row[data-id="r2"]').get_attribute("aria-expanded")
        == "false"
    )
    assert (
        page.evaluate("document.getElementById('waterfall').viewBox.baseVal.height")
        == height - 30
    )
    # the flow view folds the same steps
    assert "r2-llm" not in visible_rows(page, "flow")
    page.locator('#waterfall g.row[data-id="r2"] .caret').click()
    assert len(visible_rows(page)) == 6
    # the Show menu folds the same steps as the carets
    page.click("#ix-show summary")
    page.locator('#ix-show button[data-ix-fold="r1"]').click()
    assert "r1-search" not in visible_rows(page)
    assert (
        page.locator('#waterfall g.row[data-id="r1"]').get_attribute("aria-expanded")
        == "false"
    )
    page.locator('#ix-show button[data-ix-fold="r1"]').click()
    page.keyboard.press("Escape")
    assert len(visible_rows(page)) == 6
    page.click("#collapse")
    assert visible_rows(page) == ["planner", "r1", "r2", "final"]
    assert page.locator("#collapse").text_content() == "Expand"
    page.click("#collapse")
    assert len(visible_rows(page)) == 6
    page.locator('#waterfall g.row[data-id="r1"]').focus()
    page.keyboard.press("ArrowLeft")
    assert "r1-search" not in visible_rows(page)
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Enter")
    assert page.evaluate("__trace.selected") == "r1"


def test_critical_path_highlights_the_chain_that_sets_the_total(open_page):
    page = open_page(_nested())
    page.click("#crit")
    assert page.locator("#crit").get_attribute("aria-pressed") == "true"
    crit = page.evaluate(
        "[...document.querySelectorAll('#waterfall g.row.crit')].map(g => g.dataset.id)"
    )
    assert crit == ["planner", "r2", "r2-llm", "final"]
    page.wait_for_timeout(250)  # rows fade with a short opacity transition
    dim = page.evaluate(
        "getComputedStyle(document.querySelector('#waterfall g.row[data-id=r1]')).opacity"
    )
    assert float(dim) < 0.5
    stroke = page.evaluate(
        "getComputedStyle(document.querySelector('#waterfall g.row[data-id=r2] .bar')).stroke"
    )
    assert stroke == "rgb(245, 158, 11)"
    page.click("#crit")
    page.wait_for_timeout(250)
    assert (
        page.evaluate(
            "getComputedStyle(document.querySelector('#waterfall g.row[data-id=r1]')).opacity"
        )
        == "1"
    )


def test_theme_follows_the_system_and_the_button_toggles_it(open_page):
    page = open_page(scheme="light")
    assert page.evaluate("document.documentElement.dataset.theme") == "light"
    bg = page.evaluate(
        "getComputedStyle(document.querySelector('#waterfall rect.bg')).fill"
    )
    page.click("#theme")
    assert page.evaluate("document.documentElement.dataset.theme") == "dark"
    assert (
        page.evaluate(
            "getComputedStyle(document.querySelector('#waterfall rect.bg')).fill"
        )
        != bg
    )
    fixed = open_page(_source(theme="light"), scheme="dark")
    assert fixed.evaluate("document.documentElement.dataset.theme") == "light"


def test_zoom_buttons_keys_and_fit(open_page):
    page = open_page()
    start = page.evaluate("__trace.zoom")
    page.click("#ix-zin")
    assert page.evaluate("__trace.zoom") == pytest.approx(start * 1.25)
    assert page.locator("#ix-zoomval").text_content() == f"{round(start * 125)}%"
    page.click("#ix-fit")
    assert page.evaluate("__trace.zoom") == pytest.approx(start)
    page.keyboard.press("+")
    page.keyboard.press("+")
    assert page.evaluate("__trace.zoom") > start
    page.keyboard.press("0")
    assert page.evaluate("__trace.zoom") == pytest.approx(start)
    page.keyboard.press("-")
    assert page.evaluate("__trace.zoom") < start
    page.click("#ix-reset")
    assert page.evaluate("__ix.fitted")


def test_long_trace_fits_its_width_and_drags_down(open_page):
    rows = [
        {"id": "root", "kind": "subagent", "name": "root", "start_ms": 0, "end_ms": 600}
    ]
    rows += [
        {
            "id": f"s{i}",
            "parent": "root",
            "kind": "tool",
            "name": f"step {i}",
            "start_ms": i * 10,
            "end_ms": i * 10 + 8,
        }
        for i in range(60)
    ]
    page = open_page(
        json.dumps({"title": "Long", "steps": rows}), width=1000, height=640
    )
    box = page.locator("#waterfall").bounding_box()
    main = page.locator("main").bounding_box()
    assert box["width"] > main["width"] * 0.85 and box["height"] > main["height"]
    before = page.evaluate("__ix.view().y")
    page.mouse.move(500, 500)
    page.mouse.down()
    page.mouse.move(500, 300, steps=5)
    page.mouse.up()
    assert page.evaluate("__ix.view().y") == pytest.approx(before - 200, abs=3)
    assert page.evaluate("__trace.selected") is None  # a drag is not a click


def test_flow_labels_stay_clear_in_the_browser(open_page):
    page = open_page(width=1400, height=900)
    page.click("#v-flow")
    clashes = page.evaluate(
        """() => {
        const svg = document.getElementById('flow'), out = [];
        const box = (n) => { const b = n.getBBox(), m = n.getCTM(), s = svg.getCTM().inverse().multiply(m);
          return {x0: b.x + s.e, y0: b.y + s.f, x1: b.x + b.width + s.e, y1: b.y + b.height + s.f, n}; };
        const hit = (a, b) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
        const labels = [...svg.querySelectorAll('g.msg text')].map(box);
        const things = [...svg.querySelectorAll('g.msg .arrow, g.msg .ahead, g.msg .mark, .lanebox')].map(box);
        labels.forEach((a, i) => {
          labels.slice(i + 1).forEach((b) => { if (hit(a, b)) out.push(a.n.textContent + ' / ' + b.n.textContent); });
          things.forEach((b) => { if (hit(a, b)) out.push(a.n.textContent + ' / ' + b.n.getAttribute('class')); });
        });
        return out;
    }"""
    )
    assert clashes == []


def test_exports_are_standalone(open_page, tmp_path):
    page = open_page(_nested())
    page.locator('#waterfall g.row[data-id="r2"] .caret').click()
    page.click("#ix-export summary")
    with page.expect_download() as info:
        page.click("#ix-svg")
    assert info.value.suggested_filename == "Planner-and-researchers.svg"
    svg = Path(info.value.path()).read_text(encoding="utf-8")
    assert svg.startswith("<svg") and "<style>" in svg and "r2-llm" not in svg
    assert "tabindex" not in svg and "<script" not in svg and "data-ix" not in svg
    assert "var(--" not in svg
    page.click("#ix-export summary")
    with page.expect_download() as info:
        page.click("#ix-png")
    png = Path(info.value.path()).read_bytes()
    assert png.startswith(b"\x89PNG") and len(png) > 5000
    page.click("#ix-zin")
    with page.expect_download() as info:
        page.click("#ix-shot")
    assert info.value.suggested_filename == "Planner-and-researchers-view.png"
    shot = Path(info.value.path()).read_bytes()
    assert shot.startswith(b"\x89PNG") and len(shot) > 3000
    view = page.evaluate("__ix.viewSvgText()")
    assert 'width="1200"' in view[:400]
    page.click("#ix-export summary")
    with page.expect_download() as info:
        page.click("#ix-html")
    saved = tmp_path / "saved.html"
    saved.write_bytes(Path(info.value.path()).read_bytes())
    again = page.context.new_page()
    errors: list[str] = []
    again.on("pageerror", lambda exc: errors.append(str(exc)))
    again.on(
        "console", lambda msg: errors.append(msg.text) if msg.type == "error" else None
    )
    again.goto(saved.as_uri())
    again.locator("body[data-ready]").wait_for(state="attached")
    assert errors == []
    assert again.locator("#card").is_hidden()
    # the fold and the zoom come back, and the controls still work
    assert "r2-llm" not in visible_rows(again)
    assert not again.evaluate("__ix.fitted")
    again.click("#ix-fit")
    again.locator('#waterfall g.row[data-id="r2"] .caret').click()
    assert "r2-llm" in visible_rows(again)
    assert errors == []


def test_html_export_reopens_with_view_hidden_kinds_theme_and_critical_path(open_page):
    page = open_page()
    page.click("#v-flow")
    page.locator('#flow .legend .lg[data-kind="tool"]').click()
    page.click("#crit")
    page.click("#theme")
    theme = page.evaluate("document.documentElement.dataset.theme")
    exported = page.evaluate("__ix.htmlText()")
    assert exported.count('id="ix-state"') == 1
    page.set_content(exported)
    page.locator("body[data-ready]").wait_for(state="attached")
    assert page.evaluate("__trace.view") == "flow"
    assert page.locator("#flow").is_visible() and page.locator("#waterfall").is_hidden()
    assert page.locator("#v-flow").get_attribute("aria-pressed") == "true"
    assert "refund" not in visible_rows(page, "flow")
    assert page.locator("#crit").get_attribute("aria-pressed") == "true"
    assert page.evaluate("document.documentElement.dataset.theme") == theme
    page.click("#ix-show summary")
    page.click("#ix-showall")
    assert "refund" in visible_rows(page, "flow")
    page.locator('#flow g.msg[data-id="refund"] text.t-msg').click()
    assert page.locator("#c-title").text_content() == "calculate_refund"
    again = page.evaluate("__ix.htmlText()")
    assert again.count('id="ix-state"') == 1
    assert page.errors == []


def test_page_in_a_frame_hands_exports_to_the_host(browser):
    html = TraceRenderer().render("agent_trace", EXAMPLE, "html").content.decode()
    host = (
        "<!doctype html><body style='margin:0'><iframe id='f' sandbox='allow-scripts' style='width:900px;height:560px;border:0'></iframe>"
        "<script>window.got=[];addEventListener('message',e=>{window.got.push(e.data);"
        "if(e.data.type==='uml-mcp/plugin-ready'){f.contentWindow.postMessage({type:'uml-mcp/plugin-bridge-ready'},'*');"
        "['svg','png','html','view'].forEach(x=>f.contentWindow.postMessage({type:'uml-mcp/plugin-export',format:x},'*'));}});"
        "document.getElementById('f').srcdoc="
        + json.dumps(html).replace("</", "<\\/")
        + ";</script></body>"
    )
    context = browser.new_context(viewport={"width": 940, "height": 600})
    try:
        page = context.new_page()
        page.set_content(host)
        page.wait_for_function(
            "window.got.filter(m => m.type === 'uml-mcp/plugin-download').length >= 4",
            timeout=8000,
        )
        got = page.evaluate("window.got")
        assert [m["type"] for m in got].count("uml-mcp/plugin-ready") == 1
        names = {
            m["filename"]: m for m in got if m["type"] == "uml-mcp/plugin-download"
        }
        stem = "Support-agent-refund-window-question"
        assert set(names) == {
            f"{stem}.svg",
            f"{stem}.png",
            f"{stem}.html",
            f"{stem}-view.png",
        }
        assert base64.b64decode(names[f"{stem}.svg"]["blob"]).startswith(b"<svg")
        assert base64.b64decode(names[f"{stem}-view.png"]["blob"]).startswith(
            b"\x89PNG"
        )
        assert b"ix-state" in base64.b64decode(names[f"{stem}.html"]["blob"])
    finally:
        context.close()


def test_otel_source_renders_in_the_page(open_page):
    page = open_page(OTEL_EXAMPLE, width=560, height=430)
    assert page.errors == []
    page.evaluate("__trace.select('c1')")
    assert page.locator("#c-docs").is_visible()
    stats = page.locator("#card .stats").text_content()
    assert "1.4k" in stats and "120" in stats


def test_embedded_page_hides_its_title_and_asks_the_host_to_open_links(
    browser, tmp_path
):
    (tmp_path / "inner.html").write_bytes(
        TraceRenderer().render("agent_trace", EXAMPLE, "html").content
    )
    (tmp_path / "host.html").write_text(
        "<!doctype html><body style='margin:0'><script>window.got=[];"
        "addEventListener('message',e=>window.got.push(e.data))</script>"
        "<iframe src='inner.html' sandbox='allow-scripts' style='width:560px;height:430px;border:0'>"
        "</iframe></body>",
        encoding="utf-8",
    )
    context = browser.new_context(viewport={"width": 580, "height": 450})
    try:
        page = context.new_page()
        page.goto((tmp_path / "host.html").as_uri())
        frame = page.frame_locator("iframe")
        frame.locator("body[data-ready]").wait_for(state="attached")
        assert frame.locator("header h1").is_hidden()
        page.wait_for_function(
            "window.got.some(m => m && m.type === 'uml-mcp/plugin-ready')"
        )
        frame.locator('#waterfall g.row[data-id="answer"] .bar').click()
        frame.locator("#c-docs").click()
        page.wait_for_function(
            "window.got.some(m => m && m.type === 'uml-mcp/open-link')"
        )
        sent = page.evaluate(
            "window.got.filter(m => m && m.type === 'uml-mcp/open-link')"
        )
        assert sent == [
            {"type": "uml-mcp/open-link", "url": "https://platform.openai.com/docs"}
        ]
        frame.locator("#card .close").click()
        frame.locator('#waterfall g.row[data-id="search"] .bar').click()
        frame.locator("#card .doc .ds button").first.click()
        page.wait_for_function(
            "window.got.filter(m => m && m.type === 'uml-mcp/open-link').length === 2"
        )
        assert page.evaluate(
            "window.got.filter(m => m && m.type === 'uml-mcp/open-link')[1].url"
        ) == ("https://example.com/help/refunds")
    finally:
        context.close()
