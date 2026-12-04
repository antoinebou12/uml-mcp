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

## Gallery

The upstream example of every type, rendered by UML-MCP. The previews follow the site theme:
switch to dark mode to see each one in the upstream dark skin. Regenerate them with
`uv run python scripts/build_interactive_gallery.py`.

<div class="grid cards plugin-gallery" markdown>

-   ![Architecture](../assets/diagram-design/design_architecture.png#only-light)
    ![Architecture](../assets/diagram-design/dark/design_architecture.png#only-dark)

    `design_architecture` · Architecture

-   ![Architecture delta](../assets/diagram-design/design_architecture_delta.png#only-light)
    ![Architecture delta](../assets/diagram-design/dark/design_architecture_delta.png#only-dark)

    `design_architecture_delta` · Architecture delta

-   ![IT current-state](../assets/diagram-design/design_it_state.png#only-light)
    ![IT current-state](../assets/diagram-design/dark/design_it_state.png#only-dark)

    `design_it_state` · IT current-state

-   ![Flowchart](../assets/diagram-design/design_flowchart.png#only-light)
    ![Flowchart](../assets/diagram-design/dark/design_flowchart.png#only-dark)

    `design_flowchart` · Flowchart

-   ![Sequence](../assets/diagram-design/design_sequence.png#only-light)
    ![Sequence](../assets/diagram-design/dark/design_sequence.png#only-dark)

    `design_sequence` · Sequence

-   ![State machine](../assets/diagram-design/design_state.png#only-light)
    ![State machine](../assets/diagram-design/dark/design_state.png#only-dark)

    `design_state` · State machine

-   ![ER / data model](../assets/diagram-design/design_er.png#only-light)
    ![ER / data model](../assets/diagram-design/dark/design_er.png#only-dark)

    `design_er` · ER / data model

-   ![Steps](../assets/diagram-design/design_steps.png#only-light)
    ![Steps](../assets/diagram-design/dark/design_steps.png#only-dark)

    `design_steps` · Steps

-   ![Timeline](../assets/diagram-design/design_timeline.png#only-light)
    ![Timeline](../assets/diagram-design/dark/design_timeline.png#only-dark)

    `design_timeline` · Timeline

-   ![Git graph](../assets/diagram-design/design_git_graph.png#only-light)
    ![Git graph](../assets/diagram-design/dark/design_git_graph.png#only-dark)

    `design_git_graph` · Git graph

-   ![Swimlane](../assets/diagram-design/design_swimlane.png#only-light)
    ![Swimlane](../assets/diagram-design/dark/design_swimlane.png#only-dark)

    `design_swimlane` · Swimlane

-   ![Quadrant](../assets/diagram-design/design_quadrant.png#only-light)
    ![Quadrant](../assets/diagram-design/dark/design_quadrant.png#only-dark)

    `design_quadrant` · Quadrant

-   ![Radar / Spider](../assets/diagram-design/design_radar.png#only-light)
    ![Radar / Spider](../assets/diagram-design/dark/design_radar.png#only-dark)

    `design_radar` · Radar / Spider

-   ![Polar chart](../assets/diagram-design/design_polar.png#only-light)
    ![Polar chart](../assets/diagram-design/dark/design_polar.png#only-dark)

    `design_polar` · Polar chart

-   ![Loop](../assets/diagram-design/design_loop.png#only-light)
    ![Loop](../assets/diagram-design/dark/design_loop.png#only-dark)

    `design_loop` · Loop

-   ![Nested](../assets/diagram-design/design_nested.png#only-light)
    ![Nested](../assets/diagram-design/dark/design_nested.png#only-dark)

    `design_nested` · Nested

-   ![Tree](../assets/diagram-design/design_tree.png#only-light)
    ![Tree](../assets/diagram-design/dark/design_tree.png#only-dark)

    `design_tree` · Tree

-   ![Org chart](../assets/diagram-design/design_org_chart.png#only-light)
    ![Org chart](../assets/diagram-design/dark/design_org_chart.png#only-dark)

    `design_org_chart` · Org chart

-   ![Layer stack](../assets/diagram-design/design_layers.png#only-light)
    ![Layer stack](../assets/diagram-design/dark/design_layers.png#only-dark)

    `design_layers` · Layer stack

-   ![Exploded axonometric](../assets/diagram-design/design_exploded.png#only-light)
    ![Exploded axonometric](../assets/diagram-design/dark/design_exploded.png#only-dark)

    `design_exploded` · Exploded axonometric

-   ![Axonometric plan](../assets/diagram-design/design_axonometric_plan.png#only-light)
    ![Axonometric plan](../assets/diagram-design/dark/design_axonometric_plan.png#only-dark)

    `design_axonometric_plan` · Axonometric plan

-   ![Venn](../assets/diagram-design/design_venn.png#only-light)
    ![Venn](../assets/diagram-design/dark/design_venn.png#only-dark)

    `design_venn` · Venn

-   ![Pyramid / funnel](../assets/diagram-design/design_pyramid.png#only-light)
    ![Pyramid / funnel](../assets/diagram-design/dark/design_pyramid.png#only-dark)

    `design_pyramid` · Pyramid / funnel

-   ![Bar chart](../assets/diagram-design/design_bar.png#only-light)
    ![Bar chart](../assets/diagram-design/dark/design_bar.png#only-dark)

    `design_bar` · Bar chart

-   ![Waterfall](../assets/diagram-design/design_waterfall.png#only-light)
    ![Waterfall](../assets/diagram-design/dark/design_waterfall.png#only-dark)

    `design_waterfall` · Waterfall

-   ![Treemap](../assets/diagram-design/design_treemap.png#only-light)
    ![Treemap](../assets/diagram-design/dark/design_treemap.png#only-dark)

    `design_treemap` · Treemap

-   ![Heatmap](../assets/diagram-design/design_heatmap.png#only-light)
    ![Heatmap](../assets/diagram-design/dark/design_heatmap.png#only-dark)

    `design_heatmap` · Heatmap

-   ![Line chart](../assets/diagram-design/design_line.png#only-light)
    ![Line chart](../assets/diagram-design/dark/design_line.png#only-dark)

    `design_line` · Line chart

-   ![Gantt](../assets/diagram-design/design_gantt.png#only-light)
    ![Gantt](../assets/diagram-design/dark/design_gantt.png#only-dark)

    `design_gantt` · Gantt

-   ![Scatter plot](../assets/diagram-design/design_scatter.png#only-light)
    ![Scatter plot](../assets/diagram-design/dark/design_scatter.png#only-dark)

    `design_scatter` · Scatter plot

-   ![High-Level](../assets/diagram-design/design_high_level.png#only-light)
    ![High-Level](../assets/diagram-design/dark/design_high_level.png#only-dark)

    `design_high_level` · High-Level

-   ![Process](../assets/diagram-design/design_process.png#only-light)
    ![Process](../assets/diagram-design/dark/design_process.png#only-dark)

    `design_process` · Process

-   ![Medallion](../assets/diagram-design/design_medallion.png#only-light)
    ![Medallion](../assets/diagram-design/dark/design_medallion.png#only-dark)

    `design_medallion` · Medallion

-   ![Data flow](../assets/diagram-design/design_data_flow.png#only-light)
    ![Data flow](../assets/diagram-design/dark/design_data_flow.png#only-dark)

    `design_data_flow` · Data flow

-   ![DP integration](../assets/diagram-design/design_dp_integration.png#only-light)
    ![DP integration](../assets/diagram-design/dark/design_dp_integration.png#only-dark)

    `design_dp_integration` · DP integration

-   ![DP security matrix](../assets/diagram-design/design_dp_security_matrix.png#only-light)
    ![DP security matrix](../assets/diagram-design/dark/design_dp_security_matrix.png#only-dark)

    `design_dp_security_matrix` · DP security matrix

-   ![Sankey](../assets/diagram-design/design_sankey.png#only-light)
    ![Sankey](../assets/diagram-design/dark/design_sankey.png#only-dark)

    `design_sankey` · Sankey

-   ![Fishbone](../assets/diagram-design/design_fishbone.png#only-light)
    ![Fishbone](../assets/diagram-design/dark/design_fishbone.png#only-dark)

    `design_fishbone` · Fishbone

-   ![Wardley map](../assets/diagram-design/design_wardley.png#only-light)
    ![Wardley map](../assets/diagram-design/dark/design_wardley.png#only-dark)

    `design_wardley` · Wardley map

-   ![Kanban](../assets/diagram-design/design_kanban.png#only-light)
    ![Kanban](../assets/diagram-design/dark/design_kanban.png#only-dark)

    `design_kanban` · Kanban

-   ![User journey](../assets/diagram-design/design_journey.png#only-light)
    ![User journey](../assets/diagram-design/dark/design_journey.png#only-dark)

    `design_journey` · User journey

-   ![Service blueprint](../assets/diagram-design/design_service_blueprint.png#only-light)
    ![Service blueprint](../assets/diagram-design/dark/design_service_blueprint.png#only-dark)

    `design_service_blueprint` · Service blueprint

-   ![Deployment](../assets/diagram-design/design_deployment.png#only-light)
    ![Deployment](../assets/diagram-design/dark/design_deployment.png#only-dark)

    `design_deployment` · Deployment

-   ![Dependency graph](../assets/diagram-design/design_dependency.png#only-light)
    ![Dependency graph](../assets/diagram-design/dark/design_dependency.png#only-dark)

    `design_dependency` · Dependency graph

-   ![UML class](../assets/diagram-design/design_uml_class.png#only-light)
    ![UML class](../assets/diagram-design/dark/design_uml_class.png#only-dark)

    `design_uml_class` · UML class

-   ![Story map](../assets/diagram-design/design_story_map.png#only-light)
    ![Story map](../assets/diagram-design/dark/design_story_map.png#only-dark)

    `design_story_map` · Story map

-   ![Database schema](../assets/diagram-design/design_db_schema.png#only-light)
    ![Database schema](../assets/diagram-design/dark/design_db_schema.png#only-dark)

    `design_db_schema` · Database schema

-   ![SBGN](../assets/diagram-design/design_sbgn.png#only-light)
    ![SBGN](../assets/diagram-design/dark/design_sbgn.png#only-dark)

    `design_sbgn` · SBGN

-   ![Requirement traceability](../assets/diagram-design/design_requirement_traceability.png#only-light)
    ![Requirement traceability](../assets/diagram-design/dark/design_requirement_traceability.png#only-dark)

    `design_requirement_traceability` · Requirement traceability

-   ![Event modeling](../assets/diagram-design/design_event_modeling.png#only-light)
    ![Event modeling](../assets/diagram-design/dark/design_event_modeling.png#only-dark)

    `design_event_modeling` · Event modeling

-   ![Unit Grid](../assets/diagram-design/design_unit_grid.png#only-light)
    ![Unit Grid](../assets/diagram-design/dark/design_unit_grid.png#only-dark)

    `design_unit_grid` · Unit Grid

-   ![Schedule network](../assets/diagram-design/design_schedule_network.png#only-light)
    ![Schedule network](../assets/diagram-design/dark/design_schedule_network.png#only-dark)

    `design_schedule_network` · Schedule network

-   ![Packet structure](../assets/diagram-design/design_packet_structure.png#only-light)
    ![Packet structure](../assets/diagram-design/dark/design_packet_structure.png#only-dark)

    `design_packet_structure` · Packet structure

-   ![Procedure chart](../assets/diagram-design/design_procedure_chart.png#only-light)
    ![Procedure chart](../assets/diagram-design/dark/design_procedure_chart.png#only-dark)

    `design_procedure_chart` · Procedure chart

</div>

## Dark skin

`uml_mcp_plugin_diagram_design.theme.dark(svg)` recolours a drawing made in the default skin
to the dark skin of the upstream `style-guide.md`: each role (paper, ink, muted, accent, link,
the series palette) gets its dark value, and `rgba(45,49,66, a)` ink tints become
`rgba(245,245,245, a)`. White counts as a lifted node surface on shapes and as text on an ink
or accent fill inside `<text>` (or a `<style>` rule that sets a font). Colours outside the
palette are left alone. The README and this gallery use it for their dark previews; a test
fails if a newly vendored example uses a colour without a dark value.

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
importers, the animation controller, the "full" variants and the hand-made dark example pages
(the [dark skin](#dark-skin) recolours the light examples instead), and its PNG/PDF exporters
(UML-MCP renders PNG itself).
