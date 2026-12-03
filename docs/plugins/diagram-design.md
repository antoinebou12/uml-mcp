# Diagram Design plugin

`uml-mcp-plugin-diagram-design` brings the 54 editorial diagram types of
[diagram-design](https://github.com/cathrynlavery/diagram-design) by Cathryn Lavery (MIT) to
UML-MCP. Every upstream visual type is its own `diagram_type`, named `design_<type>`.

It ships with uml-mcp and is on by default (`plugins.bundled`):

```bash
uml-mcp plugins enable diagram-design   # only needed with plugins.bundled: false
```

## How it works

The upstream project is an agent skill: the agent picks a type, reads that type's guide and
draws one SVG by hand in a fixed house style. This plugin keeps that model.

1. The agent reads the type's skill, `.skill/skills/design_<type>/SKILL.md`, built from the
   upstream type reference, and the house-style guide `skill://uml-mcp-guides/diagram-design/SKILL.md`
   (tokens, typography, connector rules, anti-patterns, complexity budget).
2. It reads `uml://examples/design_<type>`, the upstream light example of that type.
3. It sends one `<svg>` as `code` to `validate_uml`, then to `generate_uml_image` or `generate_uml`.

| Output | What you get |
| --- | --- |
| `svg` | The drawing with an explicit size, rasterised to PNG for chat clients |
| `html` | A static page: mono eyebrow (`Quadrant · Diagram Design`), the `<title>` as a serif heading, the SVG |

Nothing in either output executes or loads from the network. Fonts fall back from Geist and
Instrument Serif to local families, because the MCP App sandbox loads no remote stylesheets.

## Source contract

`validate_uml` returns one message per problem; `generate_uml` refuses the same sources.

| Rule | Why |
| --- | --- |
| One `<svg>` root with `xmlns` and a `viewBox` | The page sizes the drawing from it |
| `<title>` and `<desc>` as direct children | The upstream accessible-SVG contract; the title becomes the heading |
| No `<script>`, `<foreignObject>`, `<iframe>`, `<object>`, `<embed>`, event handlers or `javascript:` URLs | Nothing executes |
| No remote `href`, `url()` or `@import` (links in `<a>` are allowed) | Nothing is fetched |
| No DOCTYPE or entity declarations; at most 400 KB and 8,000 elements | Safe, bounded parsing |
| No `feDropShadow`, blur filters or CSS shadows | The house style: borders, not shadows |

Upstream type guides write colours as roles (`{ink}`, `{accent @ 0.40}`); resolve them to the
values in the guide before sending. `theme` does not recolour these types.

## Types

| Type | Visual |
| --- | --- |
| `design_architecture` | Architecture |
| `design_architecture_delta` | Architecture delta |
| `design_it_state` | IT current-state |
| `design_flowchart` | Flowchart |
| `design_sequence` | Sequence |
| `design_state` | State machine |
| `design_er` | ER / data model |
| `design_steps` | Steps |
| `design_timeline` | Timeline |
| `design_git_graph` | Git graph |
| `design_swimlane` | Swimlane |
| `design_quadrant` | Quadrant |
| `design_radar` | Radar / Spider |
| `design_polar` | Polar chart |
| `design_loop` | Loop |
| `design_nested` | Nested |
| `design_tree` | Tree |
| `design_org_chart` | Org chart |
| `design_layers` | Layer stack |
| `design_exploded` | Exploded axonometric |
| `design_axonometric_plan` | Axonometric plan |
| `design_venn` | Venn |
| `design_pyramid` | Pyramid / funnel |
| `design_bar` | Bar chart |
| `design_waterfall` | Waterfall |
| `design_treemap` | Treemap |
| `design_heatmap` | Heatmap |
| `design_line` | Line chart |
| `design_gantt` | Gantt |
| `design_scatter` | Scatter plot |
| `design_high_level` | High-Level |
| `design_process` | Process |
| `design_medallion` | Medallion |
| `design_data_flow` | Data flow |
| `design_dp_integration` | DP integration |
| `design_dp_security_matrix` | DP security matrix |
| `design_sankey` | Sankey |
| `design_fishbone` | Fishbone |
| `design_wardley` | Wardley map |
| `design_kanban` | Kanban |
| `design_journey` | User journey |
| `design_service_blueprint` | Service blueprint |
| `design_deployment` | Deployment |
| `design_dependency` | Dependency graph |
| `design_uml_class` | UML class |
| `design_story_map` | Story map |
| `design_db_schema` | Database schema |
| `design_sbgn` | SBGN |
| `design_requirement_traceability` | Requirement traceability |
| `design_event_modeling` | Event modeling |
| `design_unit_grid` | Unit Grid |
| `design_schedule_network` | Schedule network |
| `design_packet_structure` | Packet structure |
| `design_procedure_chart` | Procedure chart |

The guide table in `skill://uml-mcp-guides/diagram-design/SKILL.md` says when to use each one.

## Updating from upstream

The examples, catalog and type guides are vendored at a pinned commit (recorded in
`catalog.json`):

```bash
git clone https://github.com/cathrynlavery/diagram-design ../diagram-design
uv run python scripts/vendor_diagram_design.py ../diagram-design
uv run python scripts/build_plugin_skills.py
uv run python -m mcp_core.build_static_server_card
```

The vendoring script turns each upstream example page into a standalone SVG: page CSS the
drawing uses moves into an SVG `<style>`, HTML entities and boolean attributes become XML, and
one-line HTML labels become `<text>`. Every example must pass the plugin's own validator.

Not ported: the upstream onboarding flow and brand profiles, Mermaid/draw.io/Excalidraw/PlantUML
importers, the animation controller, dark and "full" variants, and its PNG/PDF exporters
(UML-MCP renders PNG itself).
