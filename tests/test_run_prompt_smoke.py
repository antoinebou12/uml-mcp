"""scripts/run_prompt_smoke.py runs the Diagram Design prompt's plan in process."""

from __future__ import annotations

import os
import subprocess
import sys
from importlib.metadata import entry_points
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_design_prompt_passes_in_a_fresh_server():
    if "diagram-design" not in {
        e.name for e in entry_points(group="uml_mcp.renderers")
    }:
        pytest.skip("diagram-design entry point not installed in this environment")
    # A subprocess: other tests reconfigure the shared in-process server.
    env = {**os.environ, "USE_REAL_FASTMCP": "1", "PYTHONIOENCODING": "utf-8"}
    for key in ("MCP_URL_ONLY", "MOCK_FASTMCP", "UML_MCP_CONFIG"):
        env.pop(key, None)
    run = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run_prompt_smoke.py"),
            "--prompt",
            "design",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=300,
        check=False,
    )
    assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
    assert "DIAGRAM_DESIGN_SMOKE_TEST: PASS" in run.stdout
    assert run.stdout.count("[PASS]") == 9
