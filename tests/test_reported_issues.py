"""Regression tests for problems users reported in issues, pull requests and forks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import zlib
from pathlib import Path
from typing import Any

import pytest

from tools.kroki.plantuml import PlantUML

ROOT = Path(__file__).resolve().parents[1]
ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"


def _plantuml_decode(encoded: str) -> str:
    """What a PlantUML server does with the last path segment of a diagram URL."""
    bits = "".join(f"{ALPHABET.index(char):06b}" for char in encoded)
    data = bytes(int(bits[i : i + 8], 2) for i in range(0, len(bits) - 7, 8))
    return zlib.decompressobj(-15).decompress(data).decode("utf-8")


@pytest.mark.parametrize(
    "body",
    [
        "A -> B",
        "A -> B: x",
        "A -> B: xy",
        "Élève -> Système : données 日本 ✓",
        "\n".join(f"class C{i} {{\n  +field{i}: String\n}}" for i in range(200)),
    ],
    ids=["short", "plus-1", "plus-2", "unicode", "long"],
)
def test_plantuml_url_decodes_to_the_exact_source(body: str) -> None:
    """Issue #18 and two forks: some generated URLs opened a different diagram.

    The lengths cover every remainder of the 3-byte groups, where padding goes wrong.
    """
    source = f"@startuml\n{body}\n@enduml"
    url = PlantUML("https://plantuml.example/svg").get_url(source)
    encoded = url.rsplit("/", 1)[1]
    assert set(encoded) <= set(ALPHABET), "characters a URL would escape"
    assert _plantuml_decode(encoded) == source


def test_stdio_server_writes_only_protocol_messages_to_stdout(tmp_path: Path) -> None:
    """Issue #37 / PR #44: a stray print on stdout broke every stdio client."""
    env = {
        **os.environ,
        "USE_REAL_FASTMCP": "1",
        "UML_MCP_CONFIG": "none",
        "MCP_AUTH_MODE": "none",
        "MCP_URL_ONLY": "true",
        "MCP_OUTPUT_DIR": str(tmp_path),
        "PYTHONIOENCODING": "utf-8",
    }
    proc = subprocess.Popen(
        [sys.executable, str(ROOT / "server.py"), "--transport", "stdio"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        cwd=tmp_path,
        env=env,
        text=True,
        encoding="utf-8",
    )
    assert proc.stdin is not None and proc.stdout is not None

    def ask(request_id: int, method: str, params: dict[str, Any]) -> dict[str, Any]:
        assert proc.stdin is not None and proc.stdout is not None
        message = {"jsonrpc": "2.0", "id": request_id, "method": method}
        proc.stdin.write(json.dumps({**message, "params": params}) + "\n")
        proc.stdin.flush()
        for line in proc.stdout:
            packet = json.loads(line)  # anything but JSON-RPC fails here
            assert packet.get("jsonrpc") == "2.0", line
            if packet.get("id") == request_id:
                return packet["result"]
        raise AssertionError("the server closed stdout")

    try:
        client = {"name": "stdout-test", "version": "1"}
        hello = {"protocolVersion": "2025-11-25", "capabilities": {}}
        assert ask(1, "initialize", {**hello, "clientInfo": client})["serverInfo"]
        proc.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        names = {tool["name"] for tool in ask(2, "tools/list", {})["tools"]}
        assert "generate_uml" in names
        # D2 is the renderer whose module used to print while it was imported.
        for request_id, (diagram_type, code) in enumerate(
            [("d2", "a -> b"), ("class", "@startuml\nclass A\n@enduml")], start=3
        ):
            arguments = {"diagram_type": diagram_type, "code": code}
            result = ask(
                request_id,
                "tools/call",
                {"name": "generate_uml", "arguments": arguments},
            )
            assert not result.get("isError"), result
        proc.stdin.close()
        for line in proc.stdout.read().splitlines():
            json.loads(line)
    finally:
        proc.kill()
        proc.wait(timeout=30)
