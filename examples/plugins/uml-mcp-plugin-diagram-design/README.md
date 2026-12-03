# uml-mcp-plugin-diagram-design

The 54 editorial diagram types of [diagram-design](https://github.com/cathrynlavery/diagram-design)
by Cathryn Lavery (MIT) for [UML-MCP](https://github.com/antoinebou12/uml-mcp). Every upstream visual
type is its own `diagram_type`: `design_architecture`, `design_flowchart`, `design_quadrant`,
`design_sankey`, `design_wardley` and 49 more.

As in the upstream skill, the agent draws the diagram: it reads the type's guide (the agent skill
`.skill/skills/design_<type>/SKILL.md`), writes one `<svg>` in the house style and sends it. The
plugin rejects unsafe or incomplete SVG with one message per problem and serves the drawing as
`svg` (also rasterised to PNG) or as an `html` page with the editorial eyebrow and serif title.
Nothing executes and nothing is fetched.

It ships inside the `uml-mcp` package and is on by default. From a checkout:

```bash
uv pip install -e examples/plugins/uml-mcp-plugin-diagram-design
uml-mcp plugins enable diagram-design
```

| Path | What it is |
| --- | --- |
| `src/uml_mcp_plugin_diagram_design/catalog.json` | Type keys, labels and when to use each, from the upstream guide table |
| `src/uml_mcp_plugin_diagram_design/examples/*.svg` | The upstream light example of every type, as standalone SVG |
| `upstream/` | The upstream `SKILL.md`, type references and licence, used to build the agent skills |

Refresh from upstream with `scripts/vendor_diagram_design.py <checkout>`, then
`scripts/build_plugin_skills.py`. See
[`docs/plugins/diagram-design.md`](../../../docs/plugins/diagram-design.md).
