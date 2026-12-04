# Stack diagram plugin

`uml-mcp-plugin-stack-diagram` draws stack and cloud architecture diagrams in the
"engineered paper" style: white icon tiles with a name and a mono role line, nested vendor
and region groups, and labelled right-angled edges on a grid. You describe nodes, groups and
edges; the plugin lays them out, so there are no coordinates to write.

```bash
uml-mcp plugins enable stack-diagram   # ships with uml-mcp; restart the server after
```

It adds one diagram type, `stack_diagram`, rendered as `html` or `svg`. The [archify
plugin](archify.md) reuses its layout engine.

## Source format

| Field | Notes |
| --- | --- |
| `title` | Shown in the page header and as the SVG title |
| `direction` | `LR` (default), `RL`, `TB` or `BT` |
| `theme` | `auto` (default: follows the system in HTML, dark in static output), `dark` or `light` |
| `nodes[]` | `id`, `name`, `role`, `icon`, `group`, `tone` |
| `groups[]` | `id`, `name`, `parent` (for nesting), `style`, `tone`, `icon` |
| `edges[]` | `from`, `to`, `label`, `style` (`solid` or `dashed`), `tone`, `step` (1-999, a numbered badge). `source` and `target` also work |

* **Group styles:** `plain` (default), `vendor`, `aws` (square corners), `gcp`, `azure`, `dashed`.
* **Tones:** `blue`, `orange`, `green`, `purple`, `red`, `teal`, `yellow`, `gray`. Edges also take
  `accent` (the default for solid edges) and `neutral` (the default for dashed ones).
* **Limits:** 100 nodes (`plugins.settings.stack-diagram.max_nodes` can lower it), 40 groups, 240 edges.

Errors name the field and, for a bad reference, list the known ids (`edges[0].to references
unknown node 'dbb'; known: api, db`), so a model can fix its source in one retry.

## Layout

* A node's column (or row, when the flow is vertical) is its longest path from a source, so
  edges always run with the flow. Cycles are broken, and the edge that closes one is drawn
  around the outside.
* A group is packed as a unit. Units whose ranges do not overlap share a row, so a pipeline
  stays on a single line and branches stack. A group box encloses exactly its members and
  nested groups; ungrouped nodes are never inside one.
* Edges are orthogonal. The router tries a straight line, an elbow, then a detour lane around
  the outside and keeps the first route that does not cross another node.
* Edge labels sit beside their line where they cover no node, group title, step badge,
  other label or other line: the middle of the longest segment first, then other spots along
  every segment, above or below (left or right) and further out.

## Icons

Icons are built-in line glyphs (`user`, `browser`, `server`, `database`, `cache`, `cloud`,
`queue`, `lock`, `shield`, `key`, `function`, `container`, `storage`, `cdn`, `git`, `payments`,
`ai`, `api`, `mail`, `search`, `gear`, `chart`, `bell`, `mobile`, `monitor`), plus aliases such
as `postgres`, `redis`, `s3` or `kafka`. A name that is not a glyph shows a monogram badge
built from the node's name.

**Real logos.** A brand name as `icon` (`github`, `vercel`, `cloudflare`, `aws`, `azure`,
`gcp`, `openai`, `claude`, `gemini`, `mistral`, `langchain`, `huggingface`, `mcp`...), or as a word
of the node's name when `icon` is empty ("GitHub Actions"), draws the real logo. The 28 logos are
the MIT-licensed LobeHub set bundled with the D3 plugin, checked for scripts and external
references and drawn without network access; archify backs them with a white tile on dark
cards. They remain trademarks of their owners.

For any other logo, pass the node's `icon` as a base64 image data URI (SVG, PNG, JPEG or WebP,
under 1 MB). SVGs are checked and rejected if they contain scripts, event handlers or external
references.

## Interactions

The HTML page has the shared [interactive controls](interactivity.md) in its toolbar, next to
its own **Live** and theme buttons:

| Control | What it does |
| --- | --- |
| **−** / **+**, readout, **Fit**, **Reset** | Zoom, fit the drawing (beside the detail panel when it is open), or fit and show everything |
| Drag, wheel, pinch, `+` `-` `0` | Pan and zoom; a drag never counts as a click on a node |
| **Show ▾** | Hide by group style (swatches in the skin's colours) and collapse or expand each group |
| **±** on a group | Collapse it: nested groups, member nodes and their edges hide |
| Hover | Lights up a node's or edge's connections; the tooltip shows role, tag and group trail |
| Click a node | Focus it: unrelated items dim, a panel lists reach and links |
| Shift+click | The shortest path from the focused node |
| `Esc` | Closes menus and clears the focus |
| **Screenshot**, **Export ▾** | PNG of the view; SVG, PNG or an interactive HTML file (keeps hidden groups, zoom, theme and Live) |
| **Live**, theme | Animate the edges; switch light and dark |

## Themes and the viewer

The page has no network access and runs under a hash-based Content-Security-Policy, with
no inline style attributes. The static SVG uses literal
colours in the chosen theme, so it also previews as PNG on the server. In the MCP App viewer
the theme picker re-renders the diagram: it writes `theme` into the source.
