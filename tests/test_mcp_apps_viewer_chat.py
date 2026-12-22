"""How the MCP Apps viewer behaves inside a chat: theme, scrolling, gestures, versions, asks."""

from __future__ import annotations

import base64
from typing import Any

import pytest

from tests.test_mcp_apps_viewer_cases import TOOLS, Host, _svg_result, browser

__all__ = ["browser"]  # the shared Chromium fixture

MESSAGES = {**TOOLS, "message": {"text": {}}, "updateModelContext": {"text": {}}}
RESULT = "ui/notifications/tool-result"
BIG = base64.b64encode(
    b'<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900">'
    b'<rect width="1600" height="900" fill="#cde"/></svg>'
).decode()


def _zoom(host: Host) -> int:
    return int(host.frame.locator("#zoomLabel").inner_text().removesuffix("%"))


def _text_color(host: Host) -> str:
    return host.frame.locator("body").evaluate("el => getComputedStyle(el).color")


def _frame_box(host: Host) -> dict[str, float]:
    box = host.frame.locator("#frame").bounding_box()
    assert box is not None
    return box


def _open_big(browser: Any, *args: Any, **page_options: Any) -> tuple[Host, int]:
    """A drawing larger than the canvas, already shrunk to fit."""
    host = Host(browser, {}, {}, *args, **page_options)
    host.send(RESULT, _svg_result("Big", content_base64=BIG))
    host.expect(host.frame.locator("#zoomLabel")).not_to_have_text("100%")
    return host, _zoom(host)


# ------------------------------------------------------------------ host context


@pytest.mark.parametrize("system", ["light", "dark"])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_host_theme_wins_over_the_desktop_theme(
    browser: Any, theme: str, system: str
) -> None:
    host = Host(browser, {}, {}, {"theme": theme}, color_scheme=system)
    root = host.frame.locator("html")
    host.expect(root).to_have_attribute("data-theme", theme)
    expected = {"light": "rgb(29, 38, 51)", "dark": "rgb(236, 234, 228)"}
    assert _text_color(host) == expected[theme]
    # The host can switch themes while the diagram is open.
    other = "light" if theme == "dark" else "dark"
    host.send("ui/notifications/host-context-changed", {"theme": other})
    host.expect(root).to_have_attribute("data-theme", other)
    assert _text_color(host) == expected[other]


def test_desktop_theme_is_followed_when_the_host_sends_none(browser: Any) -> None:
    host = Host(browser, {}, {}, color_scheme="dark")
    root = host.frame.locator("html")
    host.expect(root).to_have_attribute("data-theme", "dark")
    host.page.emulate_media(color_scheme="light")
    host.expect(root).to_have_attribute("data-theme", "light")


def test_safe_area_insets_pad_the_view(browser: Any) -> None:
    insets = {"top": 40, "right": 0, "bottom": 20, "left": 0}
    host = Host(browser, {}, {}, {"safeAreaInsets": insets})
    padding = host.frame.locator("body").evaluate(
        "el => [getComputedStyle(el).paddingTop, getComputedStyle(el).paddingBottom]"
    )
    assert padding == ["52px", "32px"]


# ------------------------------------------------------------- scroll and gestures


def test_plain_wheel_scrolls_the_chat_until_the_diagram_is_clicked(
    browser: Any,
) -> None:
    host, fitted = _open_big(browser)
    host.page.evaluate("document.body.style.paddingBottom = '3000px'")
    box = _frame_box(host)
    host.page.mouse.move(box["x"] + 200, box["y"] + 200)
    host.page.mouse.wheel(0, 120)
    host.page.wait_for_function("window.scrollY > 0")
    assert _zoom(host) == fitted
    host.expect(host.frame.locator("#zoomHint")).to_contain_text("scroll to zoom")

    host.page.evaluate("window.scrollTo(0, 0)")
    host.page.wait_for_function("window.scrollY === 0")
    host.page.mouse.click(box["x"] + 200, box["y"] + 200)
    host.page.mouse.wheel(0, -120)
    host.expect(host.frame.locator("#zoomLabel")).not_to_have_text(f"{fitted}%")
    assert _zoom(host) > fitted
    assert host.page.evaluate("window.scrollY") == 0


def test_fullscreen_wheel_zooms_without_a_click(browser: Any) -> None:
    host, fitted = _open_big(browser, {"displayMode": "fullscreen"})
    box = _frame_box(host)
    host.page.mouse.move(box["x"] + 200, box["y"] + 200)
    host.page.mouse.wheel(0, -120)
    host.expect(host.frame.locator("#zoomLabel")).not_to_have_text(f"{fitted}%")
    assert _zoom(host) > fitted
    host.expect(host.frame.locator("#zoomHint")).to_be_hidden()


def test_ctrl_wheel_zooms_around_the_cursor(browser: Any) -> None:
    host, fitted = _open_big(browser)
    svg = host.frame.locator("#frame > svg")
    before = svg.bounding_box()
    assert before is not None
    # A point well off-centre, as a fraction of the drawing under the cursor.
    x, y = before["x"] + before["width"] * 0.2, before["y"] + before["height"] * 0.3
    host.page.mouse.move(x, y)
    host.page.keyboard.down("Control")
    host.page.mouse.wheel(0, -100)
    host.page.mouse.wheel(0, -100)
    host.page.keyboard.up("Control")
    host.expect(host.frame.locator("#zoomLabel")).not_to_have_text(f"{fitted}%")
    host.page.wait_for_timeout(100)
    after = svg.bounding_box()
    assert after is not None and after["width"] > before["width"] * 1.2
    assert (x - after["x"]) / after["width"] == pytest.approx(0.2, abs=0.01)
    assert (y - after["y"]) / after["height"] == pytest.approx(0.3, abs=0.01)


def test_two_finger_pinch_zooms_and_takes_over_touch(browser: Any) -> None:
    host, fitted = _open_big(browser, has_touch=True)
    box = _frame_box(host)
    frame = host.frame.locator("#frame")
    touch_action = "el => getComputedStyle(el).touchAction"
    assert frame.evaluate(touch_action) == "pan-y"  # one finger scrolls the chat

    cdp = host.page.context.new_cdp_session(host.page)
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2

    def fingers(kind: str, *offsets: int) -> None:
        points = [{"x": cx + dx, "y": cy, "id": i} for i, dx in enumerate(offsets)]
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    fingers("touchStart", -40, 40)
    for spread in (60, 80, 100):
        fingers("touchMove", -spread, spread)
    fingers("touchEnd")
    host.expect(host.frame.locator("#zoomLabel")).not_to_have_text(f"{fitted}%")
    assert _zoom(host) == pytest.approx(fitted * 2.5, rel=0.1)
    assert frame.evaluate(touch_action) == "none"


def test_arrow_keys_pan_a_focused_canvas(browser: Any) -> None:
    host, _ = _open_big(browser)
    host.frame.locator("#frame").focus()
    host.page.keyboard.press("ArrowRight")
    host.page.keyboard.press("ArrowDown")
    style = host.frame.locator("#frame > svg").get_attribute("style") or ""
    assert "translate(-40px, -40px)" in style


def test_panning_does_not_flood_the_host_with_sizes(browser: Any) -> None:
    host, _ = _open_big(browser)
    host.page.wait_for_timeout(200)
    before, box = host.page.evaluate("window.sizes.length"), _frame_box(host)
    assert before >= 1
    host.page.mouse.move(box["x"] + 200, box["y"] + 200)
    host.page.mouse.down()
    host.page.mouse.move(box["x"] + 400, box["y"] + 300, steps=25)
    host.page.mouse.up()
    host.page.wait_for_timeout(100)
    assert host.page.evaluate("window.sizes.length") == before


# ------------------------------------------------------------------------ versions


def _rerender(host: Host, code: str, result: dict[str, Any]) -> None:
    host.page.evaluate("r => { window.responses.rerender_diagram = r; }", result)
    host.frame.locator("#tabSource").click()
    host.frame.locator("#sourceEdit").fill(code)
    host.frame.locator("#rerenderBtn").click()


def test_versions_step_back_and_forward_and_tell_the_model(browser: Any) -> None:
    host = Host(browser, MESSAGES, {})
    f = host.frame
    drawing = f.locator("#frame svg text")
    host.send(RESULT, _svg_result("One", code="graph TD; A-->One"))
    host.expect(f.locator("#history")).to_be_hidden()
    for name in ("Two", "Three"):
        code = f"graph TD; A-->{name}"
        _rerender(host, code, _svg_result(name, code=code))
        host.expect(drawing).to_have_text(name)
    host.expect(f.locator("#historyLabel")).to_have_text("v3 of 3")
    host.expect(f.locator("#nextVersion")).to_be_disabled()

    renders = len(host.tool_calls("rerender_diagram"))
    f.locator("#prevVersion").click()
    host.expect(drawing).to_have_text("Two")
    f.locator("#prevVersion").click()
    host.expect(drawing).to_have_text("One")
    host.expect(f.locator("#prevVersion")).to_be_disabled()
    host.expect(f.locator("#sourceEdit")).to_have_value("graph TD; A-->One")
    assert len(host.tool_calls("rerender_diagram")) == renders  # nothing re-rendered
    last = host.wait_calls("ui/update-model-context", 4)[-1]["params"]
    assert last["structuredContent"]["code"] == "graph TD; A-->One"

    # Editing an old version drops the ones after it, like undo in an editor.
    _rerender(host, "graph TD; A-->Four", _svg_result("Four"))
    host.expect(f.locator("#historyLabel")).to_have_text("v2 of 2")


def test_failed_render_can_restore_the_last_good_version(browser: Any) -> None:
    host = Host(browser, MESSAGES, {})
    f = host.frame
    host.send(RESULT, _svg_result("Good", code="graph TD; A-->Good"))
    failure = {"structuredContent": {"success": False, "error": "Parse error"}}
    _rerender(host, "graph TD; broken(", failure)
    host.expect(f.locator("#issueCount")).to_have_text("1")
    f.locator("#tabDiagram").click()
    host.expect(f.locator(".notice.error")).to_contain_text("Parse error")
    f.get_by_role("button", name="Restore last good version").click()
    host.expect(f.locator("#frame svg text")).to_have_text("Good")
    host.expect(f.locator("#sourceEdit")).to_have_value("graph TD; A-->Good")
    host.expect(f.locator("#issueCount")).to_be_hidden()


def test_unsaved_draft_survives_stepping_through_versions(browser: Any) -> None:
    host = Host(browser, MESSAGES, {})
    f = host.frame
    host.send(RESULT, _svg_result("One", code="graph TD; A-->One"))
    _rerender(host, "graph TD; A-->Two", _svg_result("Two", code="graph TD; A-->Two"))
    host.expect(f.locator("#historyLabel")).to_have_text("v2 of 2")
    f.locator("#tabSource").click()
    f.locator("#sourceEdit").fill("graph TD; A-->Unsaved")
    f.locator("#prevVersion").click()
    host.expect(f.locator("#sourceEdit")).to_have_value("graph TD; A-->One")
    f.locator("#nextVersion").click()
    host.expect(f.locator("#sourceEdit")).to_have_value("graph TD; A-->Unsaved")


def test_class_editor_loads_the_version_it_shows(browser: Any) -> None:
    host = Host(browser, MESSAGES, {})
    f = host.frame

    def result(name: str) -> dict[str, Any]:
        code = f"@startuml\nclass {name}\n@enduml"
        return _svg_result(name, diagram_type="class", code=code, editable=True)

    host.send(RESULT, result("First"))
    host.expect(f.locator("#class-work")).to_be_visible()
    second = result("Second")
    _rerender(host, second["structuredContent"]["code"], second)
    host.expect(f.locator("#historyLabel")).to_have_text("v2 of 2")
    host.expect(f.locator("#pick")).to_contain_text("Second")
    f.locator("#prevVersion").click()
    host.expect(f.locator("#pick")).to_contain_text("First")
    host.expect(f.locator("#pick")).not_to_contain_text("Second")


# ---------------------------------------------------------------- ask the assistant


def test_ask_for_a_change_sends_the_request_with_unsaved_edits(browser: Any) -> None:
    host = Host(browser, MESSAGES, {})
    f = host.frame
    host.send(RESULT, _svg_result("Ask", theme="forest"))
    host.expect(f.locator("#askBtn")).to_be_disabled()
    f.locator("#tabSource").click()
    f.locator("#sourceEdit").fill("graph TD; A-->Draft")
    f.locator("#askInput").fill("  Add a payment service ")
    f.locator("#askInput").press("Enter")
    host.expect(f.locator("#status")).to_have_text("Sent to assistant")
    host.expect(f.locator("#askInput")).to_have_value("")
    (message,) = host.wait_calls("ui/message")
    (block,) = message["params"]["content"]
    assert block["type"] == "text"
    assert block["text"].startswith("Add a payment service\n")
    assert "mermaid" in block["text"] and "theme forest" in block["text"]
    assert "graph TD; A-->Draft" in block["text"]


def test_declined_ask_keeps_the_text(browser: Any) -> None:
    host = Host(browser, MESSAGES, {"ui/message": {"isError": True}})
    f = host.frame
    host.send(RESULT, _svg_result("Declined"))
    f.locator("#askInput").fill("Group the services")
    f.locator("#askBtn").click()
    host.expect(f.locator("#status")).to_contain_text("declined")
    host.expect(f.locator("#askInput")).to_have_value("Group the services")
    host.expect(f.locator("#askBtn")).to_be_enabled()


def test_ask_row_needs_a_host_that_accepts_messages(browser: Any) -> None:
    host = Host(browser, TOOLS, {})
    host.send(RESULT, _svg_result("Silent"))
    host.expect(host.frame.locator("#frame svg text")).to_have_text("Silent")
    host.expect(host.frame.locator("#askRow")).to_be_hidden()
