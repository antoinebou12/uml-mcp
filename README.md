<div align="center">

<img src="docs/assets/favicon.svg" width="84" alt="UML-MCP logo" />

# UML-MCP

**Diagrams for AI assistants.** A [Model Context Protocol](https://modelcontextprotocol.io/) server
that turns a description or diagram source into a rendered diagram, inside the chat.

[![Run Tests](https://github.com/antoinebou12/uml-mcp/actions/workflows/test.yml/badge.svg?branch=main)](https://github.com/antoinebou12/uml-mcp/actions/workflows/test.yml)
[![Deploy docs](https://github.com/antoinebou12/uml-mcp/actions/workflows/docs.yml/badge.svg?branch=main)](https://antoinebou12.github.io/uml-mcp/)
[![GitHub release](https://img.shields.io/github/v/release/antoinebou12/uml-mcp?include_prereleases)](https://github.com/antoinebou12/uml-mcp/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python >=3.12,<3.16](https://img.shields.io/badge/python-3.12%E2%80%933.15-blue.svg)](https://www.python.org/downloads/)
[![GitHub stars](https://img.shields.io/github/stars/antoinebou12/uml-mcp?style=flat)](https://github.com/antoinebou12/uml-mcp/stargazers)
[![Contributors](https://img.shields.io/github/contributors/antoinebou12/uml-mcp)](https://github.com/antoinebou12/uml-mcp/graphs/contributors)
[![Last commit](https://img.shields.io/github/last-commit/antoinebou12/uml-mcp)](https://github.com/antoinebou12/uml-mcp/commits/main)

[**Docs**](https://antoinebou12.github.io/uml-mcp/) ·
[**Quick start**](#quick-start) ·
[**Kroki diagrams**](#kroki-diagrams) ·
[**Interactive diagrams**](#interactive-diagrams) ·
[**Diagram Design**](#diagram-design) ·
[**Changelog**](CHANGELOG.md) ·
[**Contributing**](CONTRIBUTING.md)

</div>

## It works as an MCP App

In clients that support MCP Apps, diagrams open in a viewer inside the chat
(`ui://uml-mcp/diagram-viewer`): zoom, edit the source, switch theme and format, re-render, step
through a batch, and export SVG, PNG, HTML or PDF. Clients without MCP Apps get the same diagram
as an inline PNG and SVG.

<p align="center">
  <a href="docs/assets/mcp-app-demo.mp4"><img src="docs/assets/mcp-app-demo.gif" width="420" alt="Recording of the UML-MCP viewer inside a chat: four diagram tabs from one batch call, switching tabs, then re-rendering with another format." /></a>
</p>

<p align="center"><sub>One <code>generate_uml_batch</code> call returns four diagrams as tabs, then one is re-rendered in another format. <a href="docs/assets/mcp-app-demo.mp4">Full-quality video</a> · <a href="docs/integrations/mcp-app.md">more about the viewer</a>.</sub></p>

<p align="center">
  <img src="docs/assets/diagrams/client-server-chat.png" width="680" alt="UML-MCP in chat: a Client/Server Mermaid sequence diagram with URL and Playground links" />
</p>

<p align="center"><sub>In any other chat client: the inline image with links to the rendered file and an editable playground.</sub></p>

## Why UML-MCP

- **106 diagram types.** 37 through [Kroki](https://kroki.io/) (UML, Mermaid, D2, Graphviz, C4, BPMN,
  ERD, TikZ...), 15 interactive ones (cloud and stack diagrams with real logos, architecture,
  workflow and sequence diagrams, 2D/3D LLM visualisations, database schemas, dependency graphs,
  statecharts, agent traces, C4 models and timelines) and 54 editorial SVG types from
  [diagram-design](https://github.com/cathrynlavery/diagram-design).
- **Shows up in the chat.** Every client gets an inline image plus links to the rendered file and
  an editable playground. Clients with [MCP Apps](https://modelcontextprotocol.io/) also get an
  interactive viewer.
- **Ready to run.** Hosted endpoints, or local with Docker or Helm; optional Entra ID / OAuth 2.1
  SSO, audit logs and metrics. It scores 95/100 on the Manufact publishing checklist.

<p align="center">
  <a href="docs/assets/diagram-types-showcase.mp4"><img src="docs/assets/diagram-types-showcase.gif" width="640" alt="Slideshow of every diagram type UML-MCP renders: 37 Kroki types, 15 interactive types and 54 diagram-design types, then the diagram-design types in the dark skin." /></a>
</p>

<p align="center"><sub>All 106 types, one example each, rendered by UML-MCP. <a href="docs/assets/diagram-types-showcase.mp4">Full-quality video</a> (2½ min) · rebuild it with <code>uv run python scripts/build_showcase_video.py</code>.</sub></p>

## Quick start

Add the hosted server to your MCP client:

```json
"uml-mcp": {
  "transport": "http",
  "url": "https://uml-mcp.vercel.app/mcp"
}
```

Then ask, for example, *"Draw a sequence diagram of a user logging in through an API gateway."*

| Endpoint | URL |
| --- | --- |
| Primary (Vercel) | `https://uml-mcp.vercel.app/mcp` |
| Mirror (Manufact) | `https://uml-mcp.antoineboucher.info/mcp` |

Ready-made configs: [Cursor](.cursor/mcp.json) · [VS Code / Copilot](.vscode/mcp.json) ·
[Codex](.codex/config.toml) · [Claude Desktop](config/) · [Open WebUI](config/openwebui_mcp.json) ·
[all clients](config/README.md). To run it yourself:

```bash
uv tool install uml-mcp && uml-mcp setup
```

The [installation guide](docs/installation.md) covers Docker, Helm and running from source.

To explore all 15 interactive types from a checkout, use the
[local viewer preview](docs/integrations/mcp-app.md#local-viewer-preview). Its compact
example picker changes diagrams automatically and keeps export controls in the viewer.

## Kroki diagrams

37 types through [Kroki](https://kroki.io/): UML (PlantUML), Mermaid, D2, Graphviz, C4, BPMN,
ERD, TikZ and more. Call `generate_uml` / `generate_uml_image` with the `diagram_type` under
each thumbnail. Source examples live in [`examples/`](examples/) and at `uml://examples`;
notation guides are in [Diagram types](docs/diagrams/index.md). Regenerate this gallery with
`uv run python scripts/build_kroki_gallery.py`.

| | | |
| --- | --- | --- |
| [![class](docs/assets/kroki/class.png)](docs/diagrams/uml.md)<br>`class` | [![sequence](docs/assets/kroki/sequence.png)](docs/diagrams/uml.md)<br>`sequence` | [![activity](docs/assets/kroki/activity.png)](docs/diagrams/uml.md)<br>`activity` |

<details>
<summary><b>34 more Kroki previews</b></summary>

| | | |
| --- | --- | --- |
| [![usecase](docs/assets/kroki/usecase.png)](docs/diagrams/uml.md)<br>`usecase` | [![state](docs/assets/kroki/state.png)](docs/diagrams/uml.md)<br>`state` | [![component](docs/assets/kroki/component.png)](docs/diagrams/uml.md)<br>`component` |
| [![deployment](docs/assets/kroki/deployment.png)](docs/diagrams/uml.md)<br>`deployment` | [![object](docs/assets/kroki/object.png)](docs/diagrams/uml.md)<br>`object` | [![plantuml](docs/assets/kroki/plantuml.png)](docs/diagrams/uml.md)<br>`plantuml` |
| [![mermaid](docs/assets/kroki/mermaid.png)](docs/diagrams/mermaid.md)<br>`mermaid` | [![d2](docs/assets/kroki/d2.png)](docs/diagrams/d2.md)<br>`d2` | [![graphviz](docs/assets/kroki/graphviz.png)](docs/diagrams/graphviz.md)<br>`graphviz` |
| [![erd](docs/assets/kroki/erd.png)](docs/diagrams/erd.md)<br>`erd` | [![c4plantuml](docs/assets/kroki/c4plantuml.png)](docs/diagrams/c4plantuml.md)<br>`c4plantuml` | [![bpmn](docs/assets/kroki/bpmn.png)](docs/diagrams/bpmn.md)<br>`bpmn` |
| [![blockdiag](docs/assets/kroki/blockdiag.png)](docs/diagrams/blockdiag.md)<br>`blockdiag` | [![seqdiag](docs/assets/kroki/seqdiag.png)](docs/diagrams/blockdiag.md)<br>`seqdiag` | [![actdiag](docs/assets/kroki/actdiag.png)](docs/diagrams/blockdiag.md)<br>`actdiag` |
| [![nwdiag](docs/assets/kroki/nwdiag.png)](docs/diagrams/blockdiag.md)<br>`nwdiag` | [![packetdiag](docs/assets/kroki/packetdiag.png)](docs/diagrams/blockdiag.md)<br>`packetdiag` | [![rackdiag](docs/assets/kroki/rackdiag.png)](docs/diagrams/blockdiag.md)<br>`rackdiag` |
| [![dbml](docs/assets/kroki/dbml.png)](docs/diagrams/dbml.md)<br>`dbml` | [![structurizr](docs/assets/kroki/structurizr.png)](docs/diagrams/structurizr.md)<br>`structurizr` | [![tikz](docs/assets/kroki/tikz.png)](docs/diagrams/tikz.md)<br>`tikz` |
| [![ditaa](docs/assets/kroki/ditaa.png)](docs/diagrams/specialty.md)<br>`ditaa` | [![nomnoml](docs/assets/kroki/nomnoml.png)](docs/diagrams/specialty.md)<br>`nomnoml` | [![svgbob](docs/assets/kroki/svgbob.png)](docs/diagrams/specialty.md)<br>`svgbob` |
| [![goat](docs/assets/kroki/goat.png)](docs/diagrams/specialty.md)<br>`goat` | [![pikchr](docs/assets/kroki/pikchr.png)](docs/diagrams/specialty.md)<br>`pikchr` | [![excalidraw](docs/assets/kroki/excalidraw.png)](docs/diagrams/specialty.md)<br>`excalidraw` |
| [![bytefield](docs/assets/kroki/bytefield.png)](docs/diagrams/specialty.md)<br>`bytefield` | [![wavedrom](docs/assets/kroki/wavedrom.png)](docs/diagrams/specialty.md)<br>`wavedrom` | [![wireviz](docs/assets/kroki/wireviz.png)](docs/diagrams/specialty.md)<br>`wireviz` |
| [![symbolator](docs/assets/kroki/symbolator.png)](docs/diagrams/specialty.md)<br>`symbolator` | [![umlet](docs/assets/kroki/umlet.png)](docs/diagrams/specialty.md)<br>`umlet` | [![vega](docs/assets/kroki/vega.png)](docs/diagrams/specialty.md)<br>`vega` |
| [![vegalite](docs/assets/kroki/vegalite.png)](docs/diagrams/specialty.md)<br>`vegalite` | | |

</details>

## Interactive diagrams

The plugins below ship with UML-MCP and are on by default. Each type renders to an interactive HTML
page in the viewer and to a static SVG and PNG everywhere else.

| Plugin | Types | What you get |
| --- | --- | --- |
| [D3](docs/plugins/d3.md) | `d3_force` · `d3_architecture` · `d3_topology` | Force graphs and cloud diagrams with real provider and brand logos, routed with A\* |
| [Stack diagram](docs/plugins/stack-diagram.md) | `stack_diagram` | Icon tiles, nested vendor and region groups, numbered request steps |
| [Archify](docs/plugins/archify.md) | `archify_architecture` · `archify_workflow` · `archify_sequence` | Colour-coded groups, legend, three presets, click to focus and trace the shortest path |
| [LLM visualizer](docs/plugins/llm-visualizer.md) | `llm_2d` · `llm_3d` | Layer maps, autoencoder and GAN shapes, `N×` blocks and a rotatable 3D scene |
| [Database schema](docs/plugins/schema.md) | `db_schema` | ER diagrams from SQL DDL or JSON: column cards, crow's-foot keys at the column rows, search |
| [Dependency graphs](docs/plugins/deps.md) | `dependency_graph` | A project's dependency tree from `package.json`, `pyproject.toml`, `requirements.txt` or a lock file |
| [Statechart](docs/plugins/statechart.md) | `state_machine` | XState-like machines as statecharts, and a simulator that fires events, with a step log and Undo |
| [Agent traces](docs/plugins/trace.md) | `agent_trace` | An agent run as a waterfall and a flow: LLM, tool and retrieval steps with tokens, cost, retries and the critical path |
| [C4 model](docs/plugins/c4.md) | `c4_model` | One model, three C4 levels: click a system to open its containers, a container for its components |
| [Timeline](docs/plugins/timeline.md) | `timeline` | Roadmaps with swimlanes, phases, milestones, releases and dependency arrows; zoom from quarters to days |

Each image links to the plugin guide. The [complete smoke-test prompt](tests/prompts/all_interactive_plugins_smoke_test.md)
covers every interactive type, both themes, browser interactions and file exports.

| | | |
| --- | --- | --- |
| [![D3 force graph](docs/assets/interactive/d3_force.png)](docs/plugins/d3.md)<br>`d3_force` | [![D3 cloud architecture](docs/assets/interactive/d3_architecture.png)](docs/plugins/d3.md)<br>`d3_architecture` | [![D3 network topology](docs/assets/interactive/d3_topology.png)](docs/plugins/d3.md)<br>`d3_topology` |
| [![Stack diagram](docs/assets/interactive/stack_diagram.png)](docs/plugins/stack-diagram.md)<br>`stack_diagram` | [![Archify architecture](docs/assets/interactive/archify_architecture.png)](docs/plugins/archify.md)<br>`archify_architecture` | [![Archify workflow](docs/assets/interactive/archify_workflow.png)](docs/plugins/archify.md)<br>`archify_workflow` |
| [![Archify sequence](docs/assets/interactive/archify_sequence.png)](docs/plugins/archify.md)<br>`archify_sequence` | [![LLM layer map in 2D](docs/assets/interactive/llm_2d.png)](docs/plugins/llm-visualizer.md)<br>`llm_2d` | [![LLM layers in 3D](docs/assets/interactive/llm_3d.png)](docs/plugins/llm-visualizer.md)<br>`llm_3d` |
| [![Database schema](docs/assets/interactive/db_schema.png)](docs/plugins/schema.md)<br>`db_schema` | [![Project dependency graph](docs/assets/interactive/dependency_graph.png)](docs/plugins/deps.md)<br>`dependency_graph` | [![Statechart](docs/assets/interactive/state_machine.png)](docs/plugins/statechart.md)<br>`state_machine` |
| [![Agent trace waterfall](docs/assets/interactive/agent_trace.png)](docs/plugins/trace.md)<br>`agent_trace` | [![C4 system context](docs/assets/interactive/c4_model.png)](docs/plugins/c4.md)<br>`c4_model` | [![Project timeline](docs/assets/interactive/timeline.png)](docs/plugins/timeline.md)<br>`timeline` |

```json
{
  "title": "SaaS stack",
  "groups": [{"id": "vercel", "name": "Vercel", "icon": "vercel"}],
  "nodes": [
    {"id": "user", "name": "User", "icon": "user"},
    {"id": "web", "name": "Next.js", "icon": "browser", "group": "vercel"},
    {"id": "db", "name": "Neon", "icon": "database"},
    {"id": "ci", "name": "GitHub Actions"}
  ],
  "edges": [
    {"from": "user", "to": "web", "label": "HTTPS", "step": 1},
    {"from": "web", "to": "db", "label": "SQL", "step": 2},
    {"from": "ci", "to": "web", "label": "deploy", "style": "dashed"}
  ]
}
```

Send that as `stack_diagram` and you get the GitHub and Vercel logos, two numbered steps and a
dashed deploy edge. The [plugins guide](docs/plugins/index.md) has example prompts for every type
and shows how to [write your own](docs/plugins/authoring.md).

## Diagram Design

The bundled [Diagram Design plugin](docs/plugins/diagram-design.md) adds the 54 editorial diagram
types of [diagram-design](https://github.com/cathrynlavery/diagram-design) by Cathryn Lavery (MIT).
Each upstream type is its own `design_<type>`: the agent reads that type's guide and the house
style, draws one SVG by hand, and UML-MCP checks it (no scripts, no remote assets, a `<title>`
and `<desc>`) before rendering it as a static page, SVG or PNG.

| | |
| --- | --- |
| Types | 54 `design_*` types: architecture, flowchart, sequence, quadrant, Sankey, Gantt, Wardley, treemap, Venn... |
| Source | [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design), vendored with `scripts/vendor_diagram_design.py` |
| Smoke test | [Diagram Design prompt](tests/prompts/diagram_design_smoke_test.md) renders all 54 types |

The previews below are the upstream examples rendered by UML-MCP. They follow your GitHub theme:
in dark mode each one switches to the upstream dark skin (`uml_mcp_plugin_diagram_design.theme.dark`).
Regenerate both with `uv run python scripts/build_interactive_gallery.py`.

| | | |
| --- | --- | --- |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_architecture.png"><img src="docs/assets/diagram-design/design_architecture.png" alt="Architecture"></picture></a><br>`design_architecture` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_architecture_delta.png"><img src="docs/assets/diagram-design/design_architecture_delta.png" alt="Architecture delta"></picture></a><br>`design_architecture_delta` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_it_state.png"><img src="docs/assets/diagram-design/design_it_state.png" alt="IT current-state"></picture></a><br>`design_it_state` |

<details>
<summary><b>51 more <code>design_*</code> previews</b></summary>

| | | |
| --- | --- | --- |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_flowchart.png"><img src="docs/assets/diagram-design/design_flowchart.png" alt="Flowchart"></picture></a><br>`design_flowchart` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_sequence.png"><img src="docs/assets/diagram-design/design_sequence.png" alt="Sequence"></picture></a><br>`design_sequence` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_state.png"><img src="docs/assets/diagram-design/design_state.png" alt="State machine"></picture></a><br>`design_state` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_er.png"><img src="docs/assets/diagram-design/design_er.png" alt="ER / data model"></picture></a><br>`design_er` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_steps.png"><img src="docs/assets/diagram-design/design_steps.png" alt="Steps"></picture></a><br>`design_steps` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_timeline.png"><img src="docs/assets/diagram-design/design_timeline.png" alt="Timeline"></picture></a><br>`design_timeline` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_git_graph.png"><img src="docs/assets/diagram-design/design_git_graph.png" alt="Git graph"></picture></a><br>`design_git_graph` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_swimlane.png"><img src="docs/assets/diagram-design/design_swimlane.png" alt="Swimlane"></picture></a><br>`design_swimlane` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_quadrant.png"><img src="docs/assets/diagram-design/design_quadrant.png" alt="Quadrant"></picture></a><br>`design_quadrant` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_radar.png"><img src="docs/assets/diagram-design/design_radar.png" alt="Radar / Spider"></picture></a><br>`design_radar` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_polar.png"><img src="docs/assets/diagram-design/design_polar.png" alt="Polar chart"></picture></a><br>`design_polar` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_loop.png"><img src="docs/assets/diagram-design/design_loop.png" alt="Loop"></picture></a><br>`design_loop` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_nested.png"><img src="docs/assets/diagram-design/design_nested.png" alt="Nested"></picture></a><br>`design_nested` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_tree.png"><img src="docs/assets/diagram-design/design_tree.png" alt="Tree"></picture></a><br>`design_tree` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_org_chart.png"><img src="docs/assets/diagram-design/design_org_chart.png" alt="Org chart"></picture></a><br>`design_org_chart` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_layers.png"><img src="docs/assets/diagram-design/design_layers.png" alt="Layer stack"></picture></a><br>`design_layers` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_exploded.png"><img src="docs/assets/diagram-design/design_exploded.png" alt="Exploded axonometric"></picture></a><br>`design_exploded` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_axonometric_plan.png"><img src="docs/assets/diagram-design/design_axonometric_plan.png" alt="Axonometric plan"></picture></a><br>`design_axonometric_plan` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_venn.png"><img src="docs/assets/diagram-design/design_venn.png" alt="Venn"></picture></a><br>`design_venn` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_pyramid.png"><img src="docs/assets/diagram-design/design_pyramid.png" alt="Pyramid / funnel"></picture></a><br>`design_pyramid` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_bar.png"><img src="docs/assets/diagram-design/design_bar.png" alt="Bar chart"></picture></a><br>`design_bar` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_waterfall.png"><img src="docs/assets/diagram-design/design_waterfall.png" alt="Waterfall"></picture></a><br>`design_waterfall` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_treemap.png"><img src="docs/assets/diagram-design/design_treemap.png" alt="Treemap"></picture></a><br>`design_treemap` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_heatmap.png"><img src="docs/assets/diagram-design/design_heatmap.png" alt="Heatmap"></picture></a><br>`design_heatmap` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_line.png"><img src="docs/assets/diagram-design/design_line.png" alt="Line chart"></picture></a><br>`design_line` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_gantt.png"><img src="docs/assets/diagram-design/design_gantt.png" alt="Gantt"></picture></a><br>`design_gantt` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_scatter.png"><img src="docs/assets/diagram-design/design_scatter.png" alt="Scatter plot"></picture></a><br>`design_scatter` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_high_level.png"><img src="docs/assets/diagram-design/design_high_level.png" alt="High-Level"></picture></a><br>`design_high_level` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_process.png"><img src="docs/assets/diagram-design/design_process.png" alt="Process"></picture></a><br>`design_process` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_medallion.png"><img src="docs/assets/diagram-design/design_medallion.png" alt="Medallion"></picture></a><br>`design_medallion` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_data_flow.png"><img src="docs/assets/diagram-design/design_data_flow.png" alt="Data flow"></picture></a><br>`design_data_flow` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_dp_integration.png"><img src="docs/assets/diagram-design/design_dp_integration.png" alt="DP integration"></picture></a><br>`design_dp_integration` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_dp_security_matrix.png"><img src="docs/assets/diagram-design/design_dp_security_matrix.png" alt="DP security matrix"></picture></a><br>`design_dp_security_matrix` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_sankey.png"><img src="docs/assets/diagram-design/design_sankey.png" alt="Sankey"></picture></a><br>`design_sankey` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_fishbone.png"><img src="docs/assets/diagram-design/design_fishbone.png" alt="Fishbone"></picture></a><br>`design_fishbone` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_wardley.png"><img src="docs/assets/diagram-design/design_wardley.png" alt="Wardley map"></picture></a><br>`design_wardley` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_kanban.png"><img src="docs/assets/diagram-design/design_kanban.png" alt="Kanban"></picture></a><br>`design_kanban` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_journey.png"><img src="docs/assets/diagram-design/design_journey.png" alt="User journey"></picture></a><br>`design_journey` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_service_blueprint.png"><img src="docs/assets/diagram-design/design_service_blueprint.png" alt="Service blueprint"></picture></a><br>`design_service_blueprint` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_deployment.png"><img src="docs/assets/diagram-design/design_deployment.png" alt="Deployment"></picture></a><br>`design_deployment` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_dependency.png"><img src="docs/assets/diagram-design/design_dependency.png" alt="Dependency graph"></picture></a><br>`design_dependency` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_uml_class.png"><img src="docs/assets/diagram-design/design_uml_class.png" alt="UML class"></picture></a><br>`design_uml_class` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_story_map.png"><img src="docs/assets/diagram-design/design_story_map.png" alt="Story map"></picture></a><br>`design_story_map` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_db_schema.png"><img src="docs/assets/diagram-design/design_db_schema.png" alt="Database schema"></picture></a><br>`design_db_schema` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_sbgn.png"><img src="docs/assets/diagram-design/design_sbgn.png" alt="SBGN"></picture></a><br>`design_sbgn` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_requirement_traceability.png"><img src="docs/assets/diagram-design/design_requirement_traceability.png" alt="Requirement traceability"></picture></a><br>`design_requirement_traceability` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_event_modeling.png"><img src="docs/assets/diagram-design/design_event_modeling.png" alt="Event modeling"></picture></a><br>`design_event_modeling` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_unit_grid.png"><img src="docs/assets/diagram-design/design_unit_grid.png" alt="Unit Grid"></picture></a><br>`design_unit_grid` |
| <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_schedule_network.png"><img src="docs/assets/diagram-design/design_schedule_network.png" alt="Schedule network"></picture></a><br>`design_schedule_network` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_packet_structure.png"><img src="docs/assets/diagram-design/design_packet_structure.png" alt="Packet structure"></picture></a><br>`design_packet_structure` | <a href="docs/plugins/diagram-design.md"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/diagram-design/dark/design_procedure_chart.png"><img src="docs/assets/diagram-design/design_procedure_chart.png" alt="Procedure chart"></picture></a><br>`design_procedure_chart` |

</details>

## Tools

| Tool | Purpose |
| --- | --- |
| `generate_uml` | Render one diagram: image, URL and playground link |
| `generate_uml_image` | The same as an inline chat image (PNG by default) |
| `validate_uml` | Check source before rendering; errors say how to fix it |
| `list_diagram_types` | The live catalog, including plugin types |
| `generate_uml_batch` | Many diagrams in one call |

Agents with many servers connected can list fewer tools with `tools.discovery` in
`uml-mcp.yaml` (or `MCP_TOOL_DISCOVERY`); every tool stays callable.

| Mode | `tools/list` shows | Connect-time size |
| --- | --- | --- |
| `standard` (default) | every tool | ~19,000 chars |
| `search` | `generate_uml_image`, `search_tools`, `call_tool` (FastMCP BM25 tool search) | ~4,300 chars |
| `code` | `search`, `get_schema`, `execute` (FastMCP Code Mode, `uml-mcp[code-mode]`) | ~2,350 chars |

`uml-mcp tools fingerprint --check` detects tool-schema drift between deployments. See
[Tool discovery and fingerprints](docs/reference/tool-discovery.md).

Resources (`uml://types`, `uml://examples`, `uml://templates`...), prompts and skills
(`skill://uml-mcp-diagrams/SKILL.md` plus focused guides) are listed in the
[reference](docs/reference/index.md).

## Documentation

| Topic | Where |
| --- | --- |
| Getting started and tutorials | [Tutorials](docs/tutorials/index.md) |
| Diagram types and notation | [Diagram types](docs/diagrams/index.md) |
| Clients, Docker, Helm, Vercel | [Deploy](docs/deploy/index.md) |
| MCP App viewer and publishing | [MCP App](docs/integrations/mcp-app.md) |
| Configuration (`uml-mcp.yaml`) | [Configuration](docs/configuration/uml-mcp-yaml.md) |
| Enterprise SSO, audit, metrics | [Enterprise](docs/enterprise/README.md) |
| Plugins | [Plugins](docs/plugins/index.md) |
| Admin console | [Admin](docs/admin/index.md) |

## Development

```bash
uv sync --all-groups
uv run pytest
uv run ruff check . && uv run ty check
uv run uml-mcp lint --strict --min-grade A
```

About 2,400 tests, including browser tests of every interactive page inside the MCP App viewer.
See [Testing](docs/testing.md) and [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). Maintained by [Antoine Boucher](https://github.com/antoinebou12). Built on
[PlantUML](https://plantuml.com/), [Kroki](https://kroki.io/), [Mermaid](https://mermaid.js.org/),
[D2](https://d2lang.com/) and [D3](https://d3js.org/). Brand logos come from
[LobeHub Icons](https://github.com/lobehub/lobe-icons) (MIT) and remain trademarks of their owners.
The `design_*` types, guides and examples come from
[diagram-design](https://github.com/cathrynlavery/diagram-design) by Cathryn Lavery (MIT).
