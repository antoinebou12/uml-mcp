---
title: MCP App viewer
description: "The interactive diagram viewer UML-MCP serves as an MCP App: what it does, which tools open it, how plugin pages run inside it, and what clients without MCP Apps get."
---

# MCP App viewer

UML-MCP serves an interactive viewer as an [MCP App](https://modelcontextprotocol.io/) at
`ui://uml-mcp/diagram-viewer` (`text/html;profile=mcp-app`). Clients that support MCP Apps open
it inside the chat when `generate_uml`, `generate_uml_image` or `generate_uml_batch` returns.

<video controls preload="metadata" poster="../assets/mcp-app-demo.png" width="480">
  <source src="../assets/mcp-app-demo.mp4" type="video/mp4">
  <img src="../assets/mcp-app-demo.gif" width="420" alt="Recording of the UML-MCP viewer inside a chat">
</video>

*One `generate_uml_batch` call returns four C4 and class diagrams as tabs, then one is
re-rendered in another format (14 s).*

## What it does

| Feature | Details |
| --- | --- |
| View | Zoom around the cursor, pinch, pan, fit and 1:1; a gallery when a batch returns several diagrams |
| Scrolling | Inline, the wheel and one finger keep scrolling the chat. Click the diagram, hold Ctrl (⌘ on a Mac) or go fullscreen to zoom with the wheel |
| Theme | Follows the host's light or dark theme, then the system's when the host sends none |
| Edit | The Source tab shows the diagram source; edit it and re-render |
| Re-render | Pick a theme and a format; for plugin types the theme is written into the source |
| Versions | Each re-render is kept (up to 10): step back and forward with ‹ ›, or restore the last good version after a failed render |
| Ask | Describe a change and send it to the assistant with the current source, unsaved edits included (hosts that accept `ui/message`) |
| Export | SVG, PNG, HTML and, for types that render SVG, PDF, through the host's download bridge |
| Interactive pages | All 15 types from the ten bundled plugins open their HTML page in a sandboxed frame |

## Interactive plugin pages

A plugin's HTML page runs in an `iframe` with `sandbox="allow-scripts"`, loaded through
`srcdoc` so the view requests no frame domains, under the page's own hash-based
Content-Security-Policy, with no network access. Inside the viewer the page keeps only
a slim title and toolbar, since the viewer has its own header. In the archify and stack-diagram
pages you can:

- click a node to focus it: everything not connected to it dims and a panel on the right lists
  its group, tags, reach and links;
- shift-click a second node to trace the shortest path between them, highlighted, with each step
  and its edge label;
- switch the preset (archify), animate the edges with **Live**, and toggle light and dark.

## Local viewer preview

To try the viewer in a browser, start a local MCP server, then run the preview host
in another terminal:

```bash
uv run uml-mcp --transport http --host 127.0.0.1 --port 8766
uv run python scripts/run_local_viewer.py --mcp-url http://127.0.0.1:8766/mcp
```

Open `http://127.0.0.1:8767/`. The viewer fills the page. Choose an example in its
compact toolbar picker; changing the selection renders it automatically. There is
no separate render button or setup header. The preview uses real MCP tool calls and supports
SVG, PNG and HTML downloads through its browser host bridge. Messages sent with **Ask
assistant** are written to the browser console, since there is no assistant to answer. It binds to localhost;
use the options below to change the defaults.

| Launcher option | Default | Purpose |
| --- | --- | --- |
| `--mcp-url` | `http://127.0.0.1:8766/mcp` | Running UML-MCP server to call |
| `--port` | `8767` | Local browser host port |
| `--output-dir` | `.cache/local-viewer` in the checkout | Generated host and viewer HTML |

This preview tests the viewer in a local browser host. Native chat integration
still depends on the MCP client.

## Clients without MCP Apps

Nothing depends on the viewer. `generate_uml_image` returns an inline PNG (a compact preview for
large diagrams), `generate_uml` returns SVG, and every result carries the rendered image's URL and,
where the notation has one, an editable playground link.

## Run the complete smoke prompt

Use the [all-plugins smoke prompt](https://github.com/antoinebou12/uml-mcp/blob/main/tests/prompts/all_interactive_plugins_smoke_test.md)
for discovery, validation, PNG generation, HTML pages, themes and SVG/PNG/HTML exports.
The [host acceptance checklist](https://github.com/antoinebou12/uml-mcp/blob/main/tests/prompts/mcp_apps_plugin_acceptance_test.md)
adds native MCP App checks.

| Stage | Evidence to collect |
| --- | --- |
| Tool calls | Catalog contains every type, validation results, returned errors and files |
| Full assets | Downloaded SVG parses, PNG decodes, HTML opens, checksums match |
| Interaction | Visible labels and the plugin's actual controls work in the browser |
| Host downloads | Clicking Download produces a real file through the host bridge |
| Native chat | The connected client discovers the tools and opens the MCP App resource |

Record PASS, FAIL, UNVERIFIED or UNAVAILABLE for each applicable stage. A
successful render call does not establish browser interactions or native host
support. For all previews and plugin-specific controls, see the
[illustrated plugin catalog](../plugins/index.md#interactive-diagram-gallery).

## Historical publishing check

The mirror (`https://uml-mcp.antoineboucher.info/mcp`) was checked with the
[Manufact](https://manufact.com) publishing checklist on October 30, 2026: **95/100**, 30 checks
passed and 1 warning. These results describe that check, rather than current
deployment health or native client behavior.

| Area | Result | What was checked |
| --- | --- | --- |
| Protocol | 4/4 | Negotiation (v1 and v2), `tools/list`, `resources/list`, tools capability |
| Tools | 12/12 | Descriptions and titles, names, OpenAI behaviour hints, schemas, a readable tool-linked `ui://` resource, invocation metadata |
| MCP Apps | 6/7 | MIME type, one HTTPS domain, CSP covering every external origin, no nested frames. The warning asked for a view description in `_meta`; the resource now sends `_meta["openai/widgetDescription"]` on its contents, to be confirmed on the next run |
| Client compatibility | 8/8 | Skills over MCP, Claude Code field sizes, Claude name length and hints, Cursor name budget, ChatGPT unique names, file parameters |
| Policy review | partial | The platform's review agent did not finish; this is a platform step, not a server setting |

Deployment details, the viewer origin (`MCP_APP_DOMAIN`) and payload limits are in
[MCP Apps compatibility](manufact-compatibility.md).
