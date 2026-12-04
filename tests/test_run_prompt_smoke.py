"""scripts/run_prompt_smoke.py runs the Diagram Design prompt's plan in process."""

from __future__ import annotations

import os
import subprocess
import sys
from importlib.metadata import entry_points
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("discovery", ["standard", "search", "code"])
def test_design_prompt_passes_in_a_fresh_server(discovery):
    if "diagram-design" not in {
        e.name for e in entry_points(group="uml_mcp.renderers")
    }:
        pytest.skip("diagram-design entry point not installed in this environment")
    # A subprocess: other tests reconfigure the shared in-process server.
    env = dict(os.environ)
    env.update(USE_REAL_FASTMCP="1", PYTHONIOENCODING="utf-8")
    for key in ("MCP_URL_ONLY", "MOCK_FASTMCP", "UML_MCP_CONFIG", "MCP_TOOL_DISCOVERY"):
        env.pop(key, None)
    run = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run_prompt_smoke.py"),
            "--prompt",
            "design",
            "--discovery",
            discovery,
        ],
        capture_output=True,
        encoding="utf-8",
        env=env,
        timeout=300,
        check=False,
    )
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    assert f"TOOL_DISCOVERY_{discovery.upper()}: PASS" in run.stdout
    assert "DIAGRAM_DESIGN_SMOKE_TEST: PASS" in run.stdout
    assert run.stdout.count("[PASS]") == 10  # tools/list plus the prompt's nine calls
