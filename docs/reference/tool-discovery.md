---
title: Tool discovery and fingerprints
description: "Choose how clients find UML-MCP tools (standard listing, FastMCP tool search or Code Mode) and pin the tool surface with SHA-256 fingerprints."
---

# Tool discovery and fingerprints

UML-MCP has few tools, but their schemas are rich: listing all of them costs about
4,750 tokens at connect time. `tools.discovery` in `uml-mcp.yaml` (or
`MCP_TOOL_DISCOVERY`) chooses how a client finds them. Every mode keeps every tool
callable by name; only `tools/list` changes.

| Mode | `tools/list` shows | Connect-time size | Best for |
| --- | --- | --- | --- |
| `standard` (default) | all tools | ~19,000 chars | chat clients and the MCP App viewer |
| `search` | the `tools.pinned` tools, `search_tools`, `call_tool` | ~4,300 chars | agents with many MCP servers connected |
| `code` | `search`, `get_schema`, `execute` | ~2,350 chars | agents that render several diagrams per task |

```yaml
tools:
  discovery: search          # standard | search | code
  pinned: [generate_uml_image]
```

## Search mode

FastMCP's [BM25 tool search](https://gofastmcp.com/docs/servers/transforms/tool-search):
`search_tools` takes a natural-language `query` and returns up to three matching tools
as compact markdown cards (name, description, parameters, returns), about a third of
the size of their JSON definitions. `call_tool` takes `name` and `arguments` and runs
the tool through the normal pipeline (validation, auth, rate limits, audit).

```text
search_tools {"query": "check diagram source for syntax errors"}   → validate_uml card
call_tool    {"name": "validate_uml", "arguments": {"diagram_type": "mermaid", "code": "..."}}
```

Pinned tools stay listed with their full schema and their MCP App metadata, so the
default pin, `generate_uml_image`, still opens the viewer inline.

## Code Mode

FastMCP [Code Mode](https://gofastmcp.com/docs/servers/transforms/code-mode)
(experimental upstream) needs the Monty sandbox: `pip install "uml-mcp[code-mode]"`.
The agent searches, reads only the schemas it needs, then sends one `execute` call
whose Python awaits `call_tool(name, params)`. Intermediate results stay in the
sandbox; only the returned value reaches the model.

```python
types = await call_tool("list_diagram_types", {"query": "sequence"})
check = await call_tool("validate_uml", {"diagram_type": "mermaid", "code": src})
if not check["valid"]:
    return check["errors"]
out = await call_tool("generate_uml", {"diagram_type": "mermaid", "code": src})
return {"url": out["url"], "playground": out["playground"]}
```

One `execute` may make up to 25 tool calls and run for 120 seconds. The sandbox
has no file system or network; tools do the rendering.

## What changes for the MCP App viewer

Hosts decide to open the viewer from a listed tool's `_meta.ui`. In `search` mode
only pinned tools carry it; in `code` mode no listed tool does, so results come
back as text (URLs and playground links). The viewer's own calls
(`rerender_diagram`, `download_diagram`) are app-only and work in every mode;
they never appear in search results. `uml-mcp lint` reports the mode as CFG012
and a mode the server cannot honour (no Monty sandbox, an unknown pinned tool)
as CFG011.

## Tool fingerprints

Gateways and audit logs can pin the tool surface. `uml-mcp tools fingerprint`
prints, for every tool, the SHA-256 of its key and input schema (FastMCP's
[fingerprint recipe](https://gofastmcp.com/docs/servers/tool-fingerprinting)) and a
digest of the whole set. Discovery modes do not change them.

```bash
uv run uml-mcp tools fingerprint                          # print the manifest
uv run uml-mcp tools fingerprint --check manifest.json    # exit 1 on drift
uv run uml-mcp tools fingerprint --write manifest.json    # save a new baseline
```

The manifest for the default configuration is published as
[`tool-fingerprints.json`](tool-fingerprints.json); a test fails when a tool's
schema changes without it being regenerated.

## Smoke tests in each mode

`scripts/run_prompt_smoke.py --discovery search|code` runs the plugin and
Diagram Design call plans as an agent must in that mode: through `call_tool` or
one `execute` per call. It first checks that `tools/list` shows exactly that
mode's tools (`TOOL_DISCOVERY_<MODE>: PASS`).
