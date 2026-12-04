# Exploring interactive diagrams

Every interactive diagram page (the HTML output of the bundled plugins and the
`architecture` type) has the same controls. They work in a browser, inside the MCP App
viewer, and in an exported HTML file opened offline.

## Controls

| Control | What it does |
| --- | --- |
| **−** / **+**, readout | Zoom out / in around the centre; the readout shows the zoom level |
| **Fit** | Fit the whole drawing in the window |
| **Reset** | Fit again and show everything (clears hidden categories and collapsed groups) |
| **Show ▾** | Legend toggles per category (`aria-pressed`), collapse/expand per group, **Show all** |
| **±** on a group | Collapse the group (its members and their edges hide; the button shows `+N`) or expand it |
| **Screenshot** | PNG of the current view: same zoom, same hidden items |
| **Export ▾** | SVG or PNG of the whole drawing, or an HTML page that stays interactive |
| Drag, wheel, pinch | Pan, zoom at the pointer, pinch-zoom on touch screens |
| Keys | `+` / `-` zoom, `0` fit, `Esc` closes menus and clears the selection |
| Hover | Highlights the connected items and shows a small tooltip with details |

Hidden items never leave dangling edges or labels: an edge hides with either of its ends.
Each type keeps its own extras (drill-down, simulation, search, path tracing, views).

## Exports

- **SVG / PNG** export the whole drawing with the page's colours baked in, so the file
  looks the same without the page's stylesheet. Hidden items are left out.
- **Screenshot** exports what you see now, at the current zoom.
- **HTML** is the page as it was served plus your current state (hidden categories,
  collapsed groups, zoom and theme). It has no network access and reopens offline with
  every control working.

Inside the MCP App viewer the page hands files to the host through the viewer's bridge
(`uml-mcp/plugin-ready`, `uml-mcp/plugin-export`, `uml-mcp/plugin-download`), because the
sandboxed frame cannot download by itself. The viewer's own **Download** menu asks the
page for SVG, PNG or HTML the same way.

## For plugin authors

The controls come from one helper, `mcp_core.plugins.interact`, that a page inlines:

```python
from mcp_core.plugins.interact import INTERACT_CSS, ix_attrs, with_interact

script = with_interact(PAGE_JS)  # helper first, inside the page's one hashed <script>
style = PAGE_CSS + INTERACT_CSS  # inside the page's one hashed <style>
```

Put the script **last in `<body>`**: the helper captures the page as served when it starts,
and that capture is what the HTML export writes. Mark up the drawing with data attributes
(`ix_attrs(node="api", cat="service", label="API")` renders them escaped):

| Attribute | On | Meaning |
| --- | --- | --- |
| `data-ix-node="id"` | a node | hover, hide by category, hide when its group collapses |
| `data-ix-from`, `data-ix-to` | an edge and its label | hides when either end hides |
| `data-ix-group="id"` | a group or container | gets a ± button and a row in **Show** |
| `data-ix-in="g1 g2"` | a node or group | the groups it sits in (parents are followed) |
| `data-ix-cat="key"` | any item | legend category toggled from **Show** or a bound legend |
| `data-ix-label`, `data-ix-info` | any item | tooltip title and lines (`\n`-separated) |

Then create the controller in the page script:

```js
var ix = UmlInteract.create({
  main: document.querySelector('main'),      // the viewport
  stage: document.getElementById('stage'),   // transformed with CSS (default mode)
  toolbar: document.getElementById('tools'), // where the controls go
  cats: [{key: 'service', label: 'Services', color: '#2670de'}],
});
```

| Option | Use |
| --- | --- |
| `stage` | CSS-transform pan/zoom of a wrapper element (default mode) |
| `transform(k, x, y)` | drive your own transform instead, for example a `<g transform>` |
| `engine` | keep an existing engine (d3.zoom, a canvas, a time scale): `{zoomBy, fit, reset, scale, saveView, loadView}` |
| `content()`, `size()` | the drawing element and its size when the stage holds more than one SVG |
| `scope` | the element whose markup hide, collapse and hover read (default: `main`); switch it with `setScope(el)` when a page shows one of several drawings |
| `fitMode: 'width'` | Fit fills the width and starts a tall drawing at its top |
| `foldAt(el, bbox, id, scale)` | where a group's ± button goes, `{x, y}` in the group's units (default: its top-right corner) |
| `foldScale`, `maxFoldScale` | how the ± button grows when zoomed out (default: up to 3×; `false` keeps it fixed) |
| `inset()` | pixels to keep free on the right while a side panel is open |
| `svgText()`, `viewSvgText()`, `screenshot(done)`, `htmlText(state)` | replace a built-in export |
| `describe(el)` | tooltip content `{title, lines}` |
| `save()`, `restore(extra)` | extra state for the HTML export |
| `onEscape`, `onReset`, `onChange`, `onHover` | hooks |
| `tooltip: false`, `hover: false`, `folds: false`, `keys: false` | turn a part off |

The returned object has `refresh()` (re-read the markup after a re-render), `fit()`,
`zoomBy(f)`, `toggleCat(key)`, `toggleGroup(id)`, `showAll()`, `bindLegend(el, key)`,
`svgText()`, `htmlText()`, `exportAs(format)`, `state()`, `setScope(el)`,
`placeFolds()` (after the groups move) and `pauseHover(on)` (while dragging). `tests/test_plugin_interact.py`
exercises all of it on a small page and on the `architecture` page.
