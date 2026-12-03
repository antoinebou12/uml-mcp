"""The diagram-design smoke prompt covers all 54 types in three batches, and its sources work."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SRC = str(ROOT / "examples" / "plugins" / "uml-mcp-plugin-diagram-design" / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from uml_mcp_plugin_diagram_design import DiagramDesignRenderer

from mcp_core.core.config import MCP_SETTINGS

PROMPT = ROOT / "tests" / "prompts" / "diagram_design_smoke_test.md"
TEXT = PROMPT.read_text(encoding="utf-8")
RENDERER = DiagramDesignRenderer()


def batches() -> list[list[str]]:
    found = re.findall(r"^### Batch \d\n\n((?:- `\w+`\n)+)", TEXT, re.MULTILINE)
    return [re.findall(r"`(\w+)`", block) for block in found]


def source(name: str) -> str:
    match = re.search(
        rf"^### {name}\n\n```svg\n(.*?)\n```", TEXT, re.MULTILINE | re.DOTALL
    )
    assert match, name
    return match.group(1)


def test_batches_cover_every_type_once_in_catalog_order():
    groups = batches()
    assert len(groups) == 3
    assert [t for group in groups for t in group] == list(RENDERER.diagram_types)
    assert all(len(group) <= MCP_SETTINGS.batch_max_items for group in groups)


def test_plan_is_nine_batched_calls_with_one_verdict_line():
    assert "Nine calls, in this order." in TEXT
    assert TEXT.count("`generate_uml_batch` once") == 6
    assert 'backend: "plugin:diagram-design"' in TEXT
    assert "procedure incomplete" in TEXT
    for verdict in ("PASS", "FAIL - ", "UNVERIFIED - "):
        assert f"DIAGRAM_DESIGN_SMOKE_TEST: {verdict}" in TEXT


@pytest.mark.parametrize("dtype", list(RENDERER.diagram_types))
def test_shared_source_renders_for_every_type(dtype):
    shared = source("Shared source")
    assert RENDERER.validate(dtype, shared) == []
    assert RENDERER.render(dtype, shared, "svg").content.startswith(b"<svg")
    assert b"Diagram Design" in RENDERER.render(dtype, shared, "html").content


def test_invalid_source_gives_the_three_documented_diagnostics():
    expected = re.search(r"```text\n(.*?)\n```", TEXT, re.DOTALL)
    assert expected
    errors = RENDERER.validate("design_flowchart", source("Invalid source"))
    assert errors == expected.group(1).splitlines()
