---
title: MCP tools
description: "generate_uml, validate_uml, list_diagram_types, generate_uml_batch: parameters, returns, examples."
tags:
  - reference
  - tools
---

# MCP Tools Reference

`generate_uml` renders diagrams and can save to disk. `generate_uml_image` returns an inline MCP image content block (PNG by default) so clients such as Cursor and ChatGPT can show the diagram in chat; on hosted deployments it fetches bytes even when `MCP_URL_ONLY` is on. When Kroki only offers SVG for a type (for example `d2` or `bpmn`) but the client asks for `png`/`jpeg`, the server renders SVG and rasterizes locally (`format_fallback: svg_rasterized`). `validate_uml` checks inputs locally without calling Kroki and still reports the native format list. `list_diagram_types` returns the same metadata as the `uml://types` resource. `generate_uml_batch` renders several diagrams in one call (see [Configuration](../configuration.md) for `MCP_BATCH_MAX_ITEMS` and `MCP_BATCH_CONCURRENCY`). For diagram types and formats, use `uml://types` and `uml://formats`.

### MCP Apps diagram viewer

`generate_uml` and `generate_uml_image` advertise MCP Apps metadata (`_meta.ui.resourceUri` → `ui://uml-mcp/diagram-viewer`). Hosts that negotiate the `io.modelcontextprotocol/ui` extension can open that sandboxed HTML resource and display the tool result in chat. The same URI is repeated as `openai/outputTemplate` for ChatGPT clients that look for the older key. The viewer uses `structuredContent` already returned by the tool (PNG/JPEG from `content_base64`, sanitized SVG, or URL/playground text when bytes are absent). It does not call Kroki. Hosts without Apps support keep the usual markdown image and `ImageContent` blocks.

App-only helper **`rerender_diagram`** (`_meta.ui.visibility: ["app"]`) lets the viewer change theme/format via host-proxied `tools/call` without exposing a sixth tool to the model. See [Frontend integration](../integrations/frontend.md#mcp-apps-diagram-viewer).

## Progressive discovery

UML-MCP exposes a small **workflow** surface (five tools) over ~37 Kroki-backed formats rather than one MCP tool per API or diagram type. The **server** defines tools, resources (`uml://*`), and **one** diagram Skill (`skills/list` / `skill://uml-mcp-diagrams/SKILL.md`); the **client** chooses discovery order and how to chain calls. Connect-time token estimates in [`uml-mcp lint`](../developers/linting.md) include that single `skills/list` entry (CI gate 4500). Notation for each `diagram_type` lives in agent files under `.skill/skills/<diagram_type>/SKILL.md` (agent-skills index), not as extra MCP skills.

Recommended path for agents:

1. Discover types: `list_diagram_types` or `resources/read` on `uml://types` / `uml://formats` (or load `.skill/skills/<diagram_type>/SKILL.md` for notation).
2. Cheap check: `validate_uml` (prefer `strict: true` for Mermaid sequence).
3. Render: `generate_uml`, `generate_uml_image` (chat), or `generate_uml_batch`.

Optional reductions of the connect-time list: `tools.disabled` in [`uml-mcp.yaml`](../configuration/uml-mcp-yaml.md), and enterprise opt-in `auth.filter_tools_list` so read-only tokens only see `readOnlyHint` tools in `tools/list` (write calls still return 403). See [Linting](../developers/linting.md#connect-time-surface) and [Enterprise security](../enterprise/security.md).

!!! tip "Looking for the underlying Python signatures?"

    Every tool is implemented in [`mcp_core.tools.diagram_tools`](../reference/python/tools.md). The auto-generated Python API page lists the live function signature, return type, and docstring from the source.

## Rendering fallback

The server tries Kroki first. If Kroki fails or is unreachable, the pipeline can use a local `plantuml.jar` (see `PLANTUML_JAR_PATH` / `JAVA_PATH`), then a PlantUML HTTP server (`PLANTUML_SERVER` / `USE_LOCAL_PLANTUML`), or Mermaid.ink for Mermaid diagrams. Successful responses may include a `source` field (`kroki`, `plantuml_jar`, `plantuml_server`, or `mermaid_ink`) naming the backend that produced the image.

## `generate_uml`

Generates a diagram. Pass `output_dir` only when you need a file on disk; if you omit it, you get `url`, `playground`, and `content_base64` (no file write). On read-only deployments (`MCP_READ_ONLY=true`), `output_dir` is rejected; omit it and use URL/base64 only.

Parameters:

- `diagram_type` (string): Supported type (class, sequence, mermaid, d2, tikz, bpmn, graphviz, etc.). See `uml://types`.
- `code` (string): Diagram source in the syntax for that type.
- `output_dir` (string, optional): Directory to write the image. Omit for URL/base64 only.
- `output_format` (string, optional): svg, png, pdf, jpeg, txt, or base64 (default: svg). Allowed values depend on the diagram type; see `uml://formats`.
- `theme` (string, optional): a PlantUML theme (e.g. cerulean) for PlantUML-based types, or for Mermaid one of `default`, `dark`, `forest`, `neutral`, `base` (see [Mermaid](../diagrams/mermaid.md#themes)). Ignored otherwise.
- `scale` (number, optional): Scale factor for SVG only (default: 1.0, min: 0.1). Ignored for png, pdf, jpeg, etc.

Returns JSON with `code`, `url`, `playground`; `local_path` when `output_dir` was set; `content_base64` when not saving; or `error` on failure.

Example (save to disk):

```json
{
  "type": "tool",
  "name": "generate_uml",
  "args": {
    "diagram_type": "class",
    "code": "@startuml\nclass User\n@enduml",
    "output_dir": "./output"
  }
}
```

Example (URL / base64 only):

```json
{
  "type": "tool",
  "name": "generate_uml",
  "args": {
    "diagram_type": "mermaid",
    "code": "graph TD; A-->B;"
  }
}
```

## `generate_uml_image`

The default view is the diagram. Set `editable=true` only when the user asks to edit.
Omit `code` to start from a template. Call `generate_uml_image(diagram_type="sequence", editable=True)`
in an MCP Apps host with tool access, enter two participant
names and a message, then choose **Add connection**. For `class`, choose a
relationship instead. In MCP Apps, editable class diagrams open with compact
class controls. Select **Relationships** to add or remove connections and
**Hide editor** to collapse the controls. **Download** exports the current
draft locally through the host. Basic class diagrams open without waiting
for an external renderer. For advanced PlantUML syntax, use **Source** and
**Re-render**. Image-only clients continue to receive rendered previews.
Press Ctrl+Enter to render before downloading the current preview.
Switch to **Diagram** to hide the editor and back to **Source** to resume a draft.
Other types, including enabled plugins, use their own source syntax.
If a client still lists the older tool signature, use
`generate_uml_image(diagram_type="edit:sequence")` to request editing.
The `edit:` prefix works only with `generate_uml_image`.

The [browser builder](https://uml-mcp.vercel.app/builder) also registers
`generate_uml_image` in browsers with WebMCP. It uses the same MCP endpoint.
Rendering may send the source to a configured external renderer.

SVG diagrams support SVG, PNG, JPEG, PDF, standalone HTML and Base64-encoded SVG.
JPEG uses a white background. When native PDF is unavailable, the viewer
exports a raster PDF. Text and TSX depend on the renderer.
Choose Source to keep the editable text.

Renders one diagram and returns it as an inline MCP image content block so image-capable clients display the picture in chat. Prefer `output_format` `png` (most compatible); `svg` and `jpeg` are also accepted. Same diagram fields as `generate_uml`, but `output_dir` is always omitted (memory-only). On Vercel / `MCP_URL_ONLY=true`, this tool still fetches rendered bytes so `content_base64` / `ImageContent` is present. MCP Apps–capable hosts may also open `ui://uml-mcp/diagram-viewer` for the same result.

Example:

```json
{
  "type": "tool",
  "name": "generate_uml_image",
  "args": {
    "diagram_type": "mermaid",
    "code": "graph TD; A-->B;",
    "output_format": "png"
  }
}
```

## `list_diagram_types`

Returns a JSON object whose keys are diagram type names and whose values include `backend`, `description`, and `formats` (same as `uml://types`). No parameters.

## `generate_uml_batch`

Parameters:

- `items` (array of objects): each object supports the same fields as `generate_uml` except `output_dir` (not per item). Required: `diagram_type`, `code`. Optional: `output_format`, `theme`, `scale`.
- `output_dir` (string, optional): shared output directory for all items; omit for URL/base64 only.

Returns `{ "results": [ { "index": 0, ... }, ... ] }` where each entry matches `generate_uml` output or includes `error` for that index. Empty `items` or exceeding `MCP_BATCH_MAX_ITEMS` yields an `error` at the top level.

**MRTR elicitation (SEP-2322).** When the client advertises form elicitation:

- Unknown / mistyped `diagram_type` on `generate_uml` / `generate_uml_image` returns `resultType: "input_required"` with a type picker (otherwise a normal error + `suggestions`).
- `theme` values that look like page backgrounds (`light`, `dark`, `bw`, …) elicit a concrete theme for that backend.
- Batches of size ≥ `MCP_BATCH_CONFIRM_MIN` (default `8`; `0` disables) ask for confirmation before render.

Clients without elicitation keep ordinary `{ "error": ... }` responses.

**Progress and logs.** Renders run concurrently and can be slow (a Mermaid batch that falls back to mermaid.ink takes about 30 s per item), so the tool reports as it goes:

- `notifications/progress`: `0/N` when it starts, then `k/N` as each item finishes (message may include a compact JSON trailer with `index`, `diagram_type`, `url`, `ok` for hosts that parse it).
- `notifications/message`: one log per finished item, `info` for a rendered diagram (type, renderer, milliseconds) and `warning` for a failed one (the item's error).

Both are **opt-in**: the server sends them only when the request carries a `progressToken` (`progress_handler` in the FastMCP client). A client that sends no token, including one that merely registered a log handler, receives exactly the response it always did, so simple clients that read only the first event of a streamable HTTP response are unaffected. REST callers see no change either.

`results` stay in input order whatever order the renders finish in. Notifications are best effort and never fail a render.

## `validate_uml`

Validates `diagram_type`, `code`, and `output_format` locally (no network). Use before `generate_uml` to catch unsupported types or formats.

Parameters: `diagram_type`, `code`, `output_format` (default `svg`), `strict` (boolean, default `false`). When `true`, applies extra Mermaid/D2 checks only (no extra PlantUML rules beyond existing `@startuml`/`@enduml` balance).

## TikZ support

For `diagram_type: "tikz"`, `code` is TikZ/LaTeX source. You can pass a snippet (e.g. `\begin{tikzpicture}...\end{tikzpicture}`) or a full document; snippets are wrapped in a minimal standalone document. Supported output formats: svg, pdf, png, jpeg. Common TikZ libraries (e.g. shapes, arrows, positioning, pgfplots, automata) are inferred when possible. See [TikZ diagrams](../diagrams/tikz.md) for templates and examples.

Example (TikZ):

```json
{
  "type": "tool",
  "name": "generate_uml",
  "args": {
    "diagram_type": "tikz",
    "code": "\\\\begin{tikzpicture}\\\\draw (0,0) circle (1cm);\\\\end{tikzpicture}",
    "output_format": "svg"
  }
}
```
