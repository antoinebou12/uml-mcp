# LLM visualizer plugin

`uml-mcp-plugin-llm-visualizer` adds two diagram types that share one JSON source:

| Type | Output | Opens as |
| --- | --- | --- |
| `llm_2d` | `html`, `svg` | A layer and tensor-shape map |
| `llm_3d` | `html`, `svg` | A rotatable perspective scene (static isometric SVG) |

The HTML viewer has a 2D/3D switch, so either type can show both views. It runs locally
with no CDN or network access, in the sandboxed plugin frame, under a hash-based CSP.

```bash
uml-mcp plugins enable llm-visualizer   # ships with uml-mcp; restart the server after
```

## Source format

| Field | Notes |
| --- | --- |
| `title`, `subtitle`, `theme` | `theme` is `dark` (default), `light` or `auto` (static output is dark; the viewer has a toggle) |
| `layout` | `grid` (cards in columns) or `flow` (one row or column with shaped nodes; connections that skip layers arch over the row). Omitted, it is `flow` when any layer is an `encoder`, `decoder`, `bottleneck` or `vector`, else `grid` |
| `direction` | For `flow`: `LR` (default, left to right) or `TB` (top down). Shapes turn with the flow: an encoder narrows along it |
| `groups[]` | `id`, `label`, `repeat`, `color`. Layers join one with `"group": "<id>"`; it is drawn as a dashed container with an `N×` badge, and as a tinted slab on the floor in 3D |
| `layers[]` | `id` (required, unique), `label` (or `name`), `kind` (or `type`), `shape` (up to 4 integers), `repeat` (1 to 256), `color` (`#rrggbb`), `note` |
| `connections[]` | `from`, `to` (layer ids), `label`, `style` (`solid` or `dashed`); defaults to a chain in layer order |

`kind` is one of `input`, `embedding`, `attention`, `normalization`, `feedforward`,
`residual`, `router`, `expert`, `memory`, `output`, `encoder`, `decoder`, `bottleneck`,
`vector`, `decision`, `token`, `generic`. In the `flow` layout the last six get the
shapes used in autoencoder, VAE and GAN diagrams: `encoder` is a trapezoid that narrows,
`decoder` one that widens, `bottleneck` a small square, `vector` a tall bar, `decision` a
circle and `token` a chip. In 3D the encoder and decoder are frustums that narrow and widen
along the flow, so an autoencoder reads as a funnel in the interactive scene and the static SVG.

Without a `kind`, the layer's `type` is used when it names a kind or a common alias
(`tensor` is a `vector`, `latent` a `bottleneck`, `mlp` a `feedforward`...), and otherwise the
kind is inferred from the id and label: `Encoder qφ(z|x)` is an `encoder`, `Reconstruction x̂`
an `output`. An explicit `kind` always wins, and a role in the name (encoder, decoder, latent,
mean μ, log σ²) wins over a vague `type` such as `dense` or `block`.

Every card carries a glyph for its kind, the pictogram an ML reader expects: token chips
(`input`, `token`), a lookup matrix (`embedding`), a causal attention mask (`attention`), the
expand-and-contract FFN (`feedforward`), a bell curve (`normalization`), ⊕ (`residual`), a
diamond (`router`), a pool of experts (`expert`), a cylinder (`memory`) and a softmax bar
chart (`output`). In the grid, a connection that skips rows (a residual path) loops around
the right of the stack instead of hiding behind the cards.

In the `flow` layout each layer's column is its depth in the graph (the longest path from an
input), so parallel branches share a column: a VAE encoder that feeds a mean head and a
log-variance head, both merging into the sampled z, draws the two heads stacked, with curved
edges fanning out and back in. The 3D views place them side by side. In a narrow frame, such as
the chat's MCP App viewer, the layer list hides and labels scale with the zoom.
Limits: 64 layers
(`plugins.settings.llm-visualizer.max_layers` can lower it) and 160 connections.

## Interactions

The page uses the [shared interactive controls](interactivity.md) in its toolbar, next to
the 2D/3D switch and the theme toggle. The canvas keeps its own camera; the helper drives it.

| Control | What it does |
| --- | --- |
| Drag | 2D: pan. 3D: orbit (Shift+drag pans) |
| Wheel, pinch, `−` / `+` buttons, `-` / `+` keys | Zoom around the pointer (buttons and keys: the centre); the readout shows the zoom |
| Fit, `0` | Frame the whole model (3D keeps the camera angle) |
| Reset | Default camera angle, framed, everything shown again |
| Arrow keys (canvas focused) | 2D: pan. 3D: orbit (Shift pans) |
| Hover a layer | Tooltip with name, kind, group, shape, repeat, note, inputs and outputs; its connections stay lit and the rest dims. No click needed |
| Click a layer (canvas or Layers list) | Inspect it in the side panel |
| Kinds chips, Show ▾ → Kinds | Hide or show every layer of a kind (`aria-pressed` toggles); edges into hidden layers go too, so nothing dangles |
| Group `−` / `+N` button (2D), group label ▾/▸ (3D), Show ▾ → Blocks | Collapse a group (a repeated transformer block) into one box; edges from outside land on it |
| Show all, Esc | Undo every hide and collapse; Esc closes menus and the tooltip |
| Screenshot | PNG of the canvas as it is now (zoom, angle, hidden layers) |
| Export ▾ → SVG, PNG | The static drawing of the current view (2D map or isometric 3D) in the current theme, without hidden layers; a collapsed group keeps its box with a layer count |
| Export ▾ → HTML | A self-contained copy that reopens offline with the same view, mode, theme, selection, hidden kinds and collapsed groups |

Inside the chat's MCP App viewer the exports go through the host's download bridge.
