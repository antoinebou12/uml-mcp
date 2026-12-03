"""tools.discovery (standard | search | code) and tool fingerprints."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from mcp_core.core.settings_file import ToolsConfig
from mcp_core.tools import discovery
from mcp_core.tools.fingerprint import (
    diff_manifests,
    manifest_digest,
    tool_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "docs" / "reference" / "tool-fingerprints.json"


def _real_fastmcp(monkeypatch) -> None:
    """The wrapper picks mock or real FastMCP at import time; tests run mocked."""
    from fastmcp import FastMCP

    monkeypatch.setattr("mcp_core.server.fastmcp_wrapper.FastMCP", FastMCP)


@pytest.fixture
def make_server(monkeypatch):
    _real_fastmcp(monkeypatch)

    def make(mode: str | None) -> Any:
        if mode is None:
            monkeypatch.delenv(discovery.ENV_VAR, raising=False)
        else:
            monkeypatch.setenv(discovery.ENV_VAR, mode)
        from mcp_core.core.server import create_mcp_server

        return create_mcp_server()

    return make


async def _session(server: Any, calls: list[tuple[str, dict[str, Any]]]):
    from fastmcp import Client

    async with Client(server) as client:
        listed = [t.name for t in await client.list_tools()]
        results = [await client.call_tool(n, a) for n, a in calls]
    return listed, results, server.instructions or ""


def _json(result: Any) -> dict[str, Any]:
    return json.loads(result.content[0].text)


def test_env_overrides_file_and_rejects_unknown_modes(monkeypatch):
    monkeypatch.delenv(discovery.ENV_VAR, raising=False)
    assert discovery.effective_mode(ToolsConfig(discovery="search")) == "search"
    monkeypatch.setenv(discovery.ENV_VAR, " Code ")
    assert discovery.effective_mode(ToolsConfig()) == "code"
    monkeypatch.setenv(discovery.ENV_VAR, "fast")
    with pytest.raises(ValueError, match="MCP_TOOL_DISCOVERY must be one of"):
        discovery.effective_mode(ToolsConfig())


def test_validation_names_the_fix(monkeypatch):
    config = ToolsConfig(pinned=["generate_uml_image", "nope"])
    with pytest.raises(ValueError, match="unknown tools: nope"):
        discovery.validate_discovery("search", config, {"generate_uml_image"})
    discovery.validate_discovery(
        "standard", config, set()
    )  # pins only matter in search
    monkeypatch.setattr(discovery, "code_mode_available", lambda: False)
    with pytest.raises(ValueError, match=r"uml-mcp\[code-mode\]"):
        discovery.validate_discovery("code", ToolsConfig(), set())


def test_standard_lists_every_tool(make_server):
    listed, _, init = asyncio.run(_session(make_server(None), []))
    assert {"generate_uml", "validate_uml", "generate_uml_batch"} <= set(listed)
    assert "search_tools" not in listed
    assert "Tool search is on" not in init


def test_search_lists_pins_and_proxies_calls(make_server):
    calls = [
        ("search_tools", {"query": "check diagram source for syntax errors"}),
        (
            "call_tool",
            {
                "name": "validate_uml",
                "arguments": {"diagram_type": "design_venn", "code": "<svg/>"},
            },
        ),
    ]
    listed, (found, validated), init = asyncio.run(
        _session(make_server("search"), calls)
    )
    assert listed == ["generate_uml_image", "search_tools", "call_tool"]
    assert "### validate_uml" in found.content[0].text  # markdown cards, not JSON
    assert "rerender_diagram" not in found.content[0].text  # app-only stays hidden
    assert validated.structured_content["valid"] is False
    assert "search_tools" in init


def test_code_mode_chains_calls_in_one_execute(make_server):
    code = """
types = await call_tool('list_diagram_types', {'backend': 'plugin:diagram-design', 'limit': 200})
check = await call_tool('validate_uml', {'diagram_type': 'design_venn', 'code': '<svg/>'})
return {'design_types': len(types), 'valid': check['valid'],
        'first_error': check['errors'][0]}
"""
    listed, (out,), init = asyncio.run(
        _session(make_server("code"), [("execute", {"code": code})])
    )
    assert listed == ["search", "get_schema", "execute"]
    result = _json(out)
    assert result["design_types"] == 54
    assert result["valid"] is False and "xmlns" in result["first_error"]
    assert "execute" in init


def test_unsupported_server_keeps_standard(monkeypatch):
    class NoTransforms:
        pass

    monkeypatch.setenv(discovery.ENV_VAR, "search")
    mode = discovery.install_discovery(NoTransforms(), ToolsConfig(), ["validate_uml"])
    assert mode == "standard"


def test_lint_reports_discovery_problems(monkeypatch):
    from mcp_core.core.settings_file import AppConfig
    from mcp_core.quality.lint import lint_config

    tools = {"generate_uml_image": {}, "validate_uml": {}}
    monkeypatch.delenv(discovery.ENV_VAR, raising=False)
    app = AppConfig(tools=ToolsConfig(discovery="search", pinned=["gone"]))
    codes = {i.code: i for i in lint_config(app, None, tools)}
    assert codes["CFG011"].severity == "error" and "gone" in codes["CFG011"].message

    app = AppConfig(tools=ToolsConfig(discovery="search"))
    info = {i.code: i for i in lint_config(app, None, tools)}["CFG012"]
    assert "generate_uml_image, search_tools, call_tool" in info.message

    monkeypatch.setattr(discovery, "code_mode_available", lambda: False)
    app = AppConfig(tools=ToolsConfig(discovery="code"))
    assert "CFG011" in {i.code for i in lint_config(app, None, tools)}


def test_fingerprints_match_the_published_manifest(make_server):
    live = asyncio.run(tool_manifest(make_server("code")))  # modes never change them
    saved = json.loads(BASELINE.read_text(encoding="utf-8"))
    assert diff_manifests(saved["tools"], live) == [], (
        "tool schemas changed: run `uv run uml-mcp tools fingerprint "
        "--write docs/reference/tool-fingerprints.json` and note it in the changelog"
    )
    assert saved["digest"] == manifest_digest(live)
    assert all(len(v) == 64 for v in live.values())


def test_diff_names_every_kind_of_drift():
    saved = {"a": "1", "b": "2", "c": "3"}
    live = {"b": "2", "c": "9", "d": "4"}
    assert diff_manifests(saved, live) == ["removed: a", "added: d", "changed: c"]
    assert manifest_digest({"x": "1", "y": "2"}) == manifest_digest(
        {"y": "2", "x": "1"}
    )


def test_cli_check_fails_on_drift(tmp_path, monkeypatch):
    from mcp_core.cli.app import main

    _real_fastmcp(monkeypatch)
    monkeypatch.delenv(discovery.ENV_VAR, raising=False)
    saved = json.loads(BASELINE.read_text(encoding="utf-8"))
    saved["tools"]["validate_uml"] = "0" * 64
    drifted = tmp_path / "old.json"
    drifted.write_text(json.dumps(saved), encoding="utf-8")
    assert main(["tools", "fingerprint", "--check", str(BASELINE)]) == 0
    assert main(["tools", "fingerprint", "--check", str(drifted)]) == 1
    written = tmp_path / "new.json"
    assert main(["tools", "fingerprint", "--write", str(written)]) == 0
    assert json.loads(written.read_text(encoding="utf-8")) == json.loads(
        BASELINE.read_text(encoding="utf-8")
    )
