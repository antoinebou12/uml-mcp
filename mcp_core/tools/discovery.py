"""Tool discovery modes (``tools.discovery`` in ``uml-mcp.yaml``).

* ``standard``: ``tools/list`` carries every tool (the default).
* ``search``: FastMCP's BM25 tool search. ``tools/list`` carries the pinned tools
  plus ``search_tools`` (natural-language query) and ``call_tool`` (name and
  arguments). About a third of the connect-time tokens of ``standard``.
* ``code``: FastMCP Code Mode. ``tools/list`` carries ``search``, ``get_schema``
  and ``execute``; ``execute`` runs a short Python block in the Monty sandbox that
  awaits ``call_tool(name, params)``, so an agent can validate, render and
  collect several diagrams in one round trip and only the returned value reaches
  the model. Needs ``uml-mcp[code-mode]`` (``pydantic-monty``).

Every mode keeps every tool callable by name; the modes change discovery, not
access. App-only tools (``rerender_diagram``, ``download_diagram``) never appear
in search results and stay callable from the MCP App viewer.
"""

from __future__ import annotations

import importlib.util
import logging
import os
from typing import Any, Literal, cast

from mcp_core.core.settings_file import ToolsConfig

logger = logging.getLogger(__name__)

Mode = Literal["standard", "search", "code"]
MODES: tuple[Mode, ...] = ("standard", "search", "code")
ENV_VAR = "MCP_TOOL_DISCOVERY"
#: Code Mode limits: one ``execute`` may render a whole batch but not loop forever.
CODE_MAX_TOOL_CALLS = 25
CODE_WALL_CLOCK_SECONDS = 120.0

INSTRUCTIONS: dict[Mode, str] = {
    "standard": "",
    "search": (
        " Tool search is on: tools/list shows only the pinned tools. Call "
        "search_tools with what you need (for example 'validate diagram source' or "
        "'render several diagrams'), then call_tool with the returned name and "
        "arguments."
    ),
    "code": (
        " Code Mode is on: use search to find a tool, get_schema for its "
        "parameters, then execute a short Python block that awaits "
        "call_tool(name, params). Chain list_diagram_types, validate_uml and "
        "generate_uml in one execute and return only what the user needs (URLs, "
        "errors)."
    ),
}


def effective_mode(config: ToolsConfig) -> Mode:
    """``tools.discovery``, overridden by ``MCP_TOOL_DISCOVERY`` when set."""
    raw = (os.environ.get(ENV_VAR) or "").strip().lower()
    if not raw:
        return config.discovery
    if raw not in MODES:
        raise ValueError(f"{ENV_VAR} must be one of {', '.join(MODES)} (got {raw!r}).")
    return cast(Mode, raw)


def code_mode_available() -> bool:
    return importlib.util.find_spec("pydantic_monty") is not None


def validate_discovery(mode: Mode, config: ToolsConfig, tools: set[str]) -> None:
    """Raise ``ValueError`` for a configuration the server cannot honour."""
    if mode == "code" and not code_mode_available():
        raise ValueError(
            'tools.discovery: code needs the Monty sandbox: pip install "uml-mcp[code-mode]".'
        )
    unknown = sorted(set(config.pinned) - tools)
    if mode == "search" and unknown:
        raise ValueError(f"tools.pinned lists unknown tools: {', '.join(unknown)}.")


def build_transform(mode: Mode, pinned: list[str]) -> Any | None:
    if mode == "search":
        from fastmcp.server.transforms.search import (
            BM25SearchTransform,
            serialize_tools_for_output_markdown,
        )

        return BM25SearchTransform(
            max_results=3,
            always_visible=list(pinned),
            # Markdown tool cards cost about a third of the JSON definitions.
            search_result_serializer=serialize_tools_for_output_markdown,
        )
    if mode == "code":
        from fastmcp.experimental.transforms.code_mode import (
            CodeMode,
            GetSchemas,
            Search,
        )

        return CodeMode(
            discovery_tools=[
                Search(default_detail="brief", default_limit=5),
                GetSchemas(default_detail="detailed"),
            ],
            max_tool_calls=CODE_MAX_TOOL_CALLS,
            wall_clock_timeout_secs=CODE_WALL_CLOCK_SECONDS,
        )
    return None


def install_discovery(server: Any, config: ToolsConfig, tools: list[str]) -> Mode:
    """Add the transform for the configured mode; returns the mode in effect."""
    mode = effective_mode(config)
    if mode == "standard":
        return mode
    add_transform = getattr(server, "add_transform", None)
    if not callable(add_transform):  # the offline mock server has no transforms
        logger.warning("tools.discovery=%s needs FastMCP transforms; ignored", mode)
        return "standard"
    validate_discovery(mode, config, set(tools))
    pinned = [name for name in config.pinned if name in tools]
    add_transform(build_transform(mode, pinned))
    logger.info("Tool discovery mode: %s", mode)
    return mode


__all__ = [
    "ENV_VAR",
    "INSTRUCTIONS",
    "MODES",
    "build_transform",
    "code_mode_available",
    "effective_mode",
    "install_discovery",
    "validate_discovery",
]
