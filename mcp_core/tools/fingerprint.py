"""Tool fingerprints: detect schema drift between deployments.

Follows FastMCP's tool-fingerprinting recipe: SHA-256 of the canonical JSON of
the tool key (``tool:<name>@<version>``) and its input schema. A gateway, router
or audit log can pin these values; ``uml-mcp tools fingerprint --check`` fails
when a deployment's tools no longer match a saved manifest.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def _canonical(payload: Any) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def tool_fingerprint(tool: Any) -> str:
    dumped = tool.to_mcp_tool().model_dump(
        mode="json", by_alias=True, exclude_none=True
    )
    payload = {"key": tool.key, "inputSchema": dumped.get("inputSchema")}
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


async def tool_manifest(server: Any) -> dict[str, str]:
    """``{tool name: fingerprint}`` for every tool the server registers.

    Uses the server's own tool registry, not ``tools/list``: discovery modes
    hide tools from the listing but every tool stays callable, so all of them
    belong in the manifest.
    """
    provider = server.local_provider
    tools = await provider.list_tools()
    return {
        tool.name: tool_fingerprint(tool)
        for tool in sorted(tools, key=lambda t: t.name)
    }


def manifest_digest(manifest: dict[str, str]) -> str:
    """One value for the whole tool surface (stable across dict order)."""
    return hashlib.sha256(_canonical(manifest).encode("utf-8")).hexdigest()


def diff_manifests(saved: dict[str, str], live: dict[str, str]) -> list[str]:
    """Human-readable drift lines; empty when the manifests match."""
    lines = [f"removed: {name}" for name in sorted(saved.keys() - live.keys())]
    lines += [f"added: {name}" for name in sorted(live.keys() - saved.keys())]
    lines += [
        f"changed: {name}"
        for name in sorted(saved.keys() & live.keys())
        if saved[name] != live[name]
    ]
    return lines


__all__ = ["diff_manifests", "manifest_digest", "tool_fingerprint", "tool_manifest"]
