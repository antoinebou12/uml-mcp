"""The interactive-plugin smoke prompt stays one batched plan covering every bundled type."""

from __future__ import annotations

import importlib
import json
import re
import sys
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
for _source in (ROOT / "examples" / "plugins").glob("*/src"):
    if str(_source) not in sys.path:
        sys.path.insert(0, str(_source))

from uml_mcp_plugin_d3 import D3Renderer

from mcp_core.plugins.loader import BUNDLED_RENDERERS

PROMPT = ROOT / "tests" / "prompts" / "all_interactive_plugins_smoke_test.md"
BATCH_A = (
    "d3_force",
    "d3_architecture",
    "d3_topology",
    "stack_diagram",
    "archify_architecture",
    "archify_workflow",
    "archify_sequence",
    "llm_2d",
)
BATCH_B = (
    "llm_3d",
    "db_schema",
    "dependency_graph",
    "state_machine",
    "agent_trace",
    "c4_model",
    "timeline",
)

PROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
ENTRY_POINTS = PROJECT["project"]["entry-points"]["uml_mcp.renderers"]
RENDERERS: dict[str, Any] = {}
#: Bundled renderers whose pages are static; their own smoke prompt covers them.
STATIC_RENDERERS = frozenset({"diagram-design"})
for _name in sorted(BUNDLED_RENDERERS - STATIC_RENDERERS):
    _module, _class = ENTRY_POINTS[_name].split(":")
    _renderer = getattr(importlib.import_module(_module), _class)()
    RENDERERS.update(dict.fromkeys(_renderer.diagram_types, _renderer))


def prompt_sources() -> dict[str, str]:
    text = PROMPT.read_text(encoding="utf-8")
    sections = re.split(r"^#### (\w+)\s*$", text, flags=re.MULTILINE)
    found: dict[str, str] = {}
    for index in range(1, len(sections), 2):
        name, body = sections[index], sections[index + 1]
        match = re.search(r"```json\s*(.*?)\s*```", body, re.DOTALL)
        if name == "llm_3d":
            assert match is None
            assert "Same JSON as `llm_2d`" in body
            continue
        assert match, name
        found[name] = match.group(1)
    found["llm_3d"] = found["llm_2d"]
    return found


def test_prompt_is_one_batched_plan_and_covers_every_type():
    text = PROMPT.read_text(encoding="utf-8")
    sources = prompt_sources()
    headings = re.findall(r"^#### (\w+)", text, flags=re.MULTILINE)
    assert headings == list(BATCH_A + BATCH_B)
    assert set(headings) == set(RENDERERS), "every bundled type is in a batch"
    assert set(sources) == set(headings)
    assert "Eight calls, in this order." in text
    assert text.count("`generate_uml_batch` once") == 4
    assert "theme: light" in text and "theme: dark" in text
    assert "procedure incomplete" in text
    assert "links[0].target 'missing': no such node" in text
    assert "download_diagram" in text
    assert "Repeat each type" not in text
    assert "each plugin family" not in text
    assert "ALL_PLUGIN_SMOKE_TEST: PASS" in text
    assert "ALL_PLUGIN_SMOKE_TEST: UNVERIFIED" in text


def test_invalid_force_source_names_the_missing_node():
    text = PROMPT.read_text(encoding="utf-8")
    invalid = re.search(
        r"```json\s*(\{\"title\":\"broken\".*?\})\s*```", text, re.DOTALL
    )
    assert invalid
    errors = D3Renderer().validate("d3_force", invalid.group(1))
    assert errors == ["links[0].target 'missing': no such node"]


@pytest.mark.parametrize("dtype", BATCH_A + BATCH_B)
def test_every_prompt_source_validates_and_renders(dtype: str):
    source = prompt_sources()[dtype]
    json.loads(source)
    renderer = RENDERERS[dtype]
    assert renderer.validate(dtype, source) == []
    svg = renderer.render(dtype, source, "svg").content.decode()
    assert svg.startswith("<svg") and "<script" not in svg
    html = renderer.render(dtype, source, "html").content.decode()
    assert html.startswith("<!doctype html>")


def test_vercel_explicitly_enables_every_interactive_plugin():
    config = yaml.safe_load((ROOT / "uml-mcp.vercel.yaml").read_text())
    assert config["plugins"]["bundled"] is True
    assert set(config["plugins"]["enabled"]) == BUNDLED_RENDERERS


@pytest.mark.parametrize("dtype", BATCH_A + BATCH_B)
def test_prompt_sources_are_namespaced_svg_and_mime_typed(dtype: str):
    source = prompt_sources()[dtype]
    renderer = RENDERERS[dtype]
    svg = renderer.render(dtype, source, "svg")
    assert svg.mime_type == "image/svg+xml"
    assert ET.fromstring(svg.content).tag == "{http://www.w3.org/2000/svg}svg"
    assert renderer.render(dtype, source, "html").mime_type.startswith("text/html")
