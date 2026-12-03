---
name: design_flowchart
description: >-
  Draws a Flowchart as editorial SVG for uml-mcp (diagram_type=design_flowchart, bundled plugin diagram-design). Use when the user asks for decision logic with branches; follow this guide, then call validate_uml, then generate_uml_image (chat PNG) or generate_uml with output_format html.
---

# design_flowchart diagram (uml-mcp plugin `diagram-design`)

**`diagram_type`:** `design_flowchart`  
**Backend:** `plugin:diagram-design` (bundled with uml-mcp, on by default)  
**Output formats:** html, svg

Flowchart in the diagram-design editorial style: Decision logic with branches. Source is one hand-drawn SVG; html or svg

Load the workflow skill [uml-mcp-diagrams](../uml-mcp-diagrams/SKILL.md) and the house-style guide `skill://uml-mcp-guides/diagram-design/SKILL.md` (tokens, typography, connector rules, anti-patterns). The type guide below is the upstream [diagram-design](https://github.com/cathrynlavery/diagram-design) reference by Cathryn Lavery (MIT).

## Source contract

- One `<svg>` root with `xmlns="http://www.w3.org/2000/svg"` and a `viewBox`; no HTML page around it. The plugin adds the eyebrow, the serif heading and the page.
- `<title>` (the heading) and `<desc>` (one sentence) as direct children of `<svg>`.
- Resolve every role placeholder (`{ink}`, `{accent @ 0.40}`, `{node-name}`) to the values in the guide's tokens before sending.
- Rejected, with one message per problem: `<script>`, `<foreignObject>`, event handlers, `javascript:` URLs, remote `href`/`url()`/`@import`, DOCTYPE or entities, shadows and blur filters, and sources over 400 KB.
- Shared classes go in one `<style>` element inside the SVG; fonts fall back to local families (`Geist, system-ui, sans-serif`), because remote stylesheets are not loaded.

## Styling

Colours live in the SVG. Use the house tokens from the guide (light paper `#f5f5f5`, ink `#2d3142`, one or two `#bf4520` accents); `theme` does not recolour these types.

## Example source

Read `uml://examples/design_flowchart`: the upstream light example (7 KB), which validates and renders as is. Start a new drawing from `uml://templates/design_flowchart`.

## Type guide: Flowchart

## Flowchart

**Best for:** decision logic, algorithms, user-facing branching flows ("Should I…?"), onboarding routing, support-triage trees.

**Not this type:** people and paperwork moving through an administrative procedure, with handoffs, delays, inspections and filing → **Procedure chart** (`type-procedure-chart.md`). There a diamond means *inspection*; here it means *decision*. Never mix the two meanings in one legend.

### Layout conventions
- Shape carries type, not color:
  - **Oval** (`rx=20`) — start / end
  - **Rectangle** (`rx=6`) — step / action
  - **Diamond** — decision (≤3 exits)
  - **Small filled ink dot** (`r=4`) — merge point where branches rejoin
- Flow runs top→down. From a diamond, conventional exits: Yes to the right, No below — but label every outgoing arrow regardless.
- Use coral on the happy path *or* on the single most consequential decision — never on every decision.
- If two arrows must cross, use a small arc jump on one so the crossing is readable.

### Anti-patterns
- Using fill color to signal node type (shape does that).
- Decision diamond with 4+ exits — refactor into nested diamonds.
- Unlabeled decision branches.

### Examples
- `assets/example-flowchart.html` — minimal light
- `assets/example-flowchart-dark.html` — minimal dark
- `assets/example-flowchart-full.html` — full editorial
