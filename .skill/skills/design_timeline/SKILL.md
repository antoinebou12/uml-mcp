---
name: design_timeline
description: >-
  Draws a Timeline as editorial SVG for uml-mcp (diagram_type=design_timeline, bundled plugin diagram-design). Use when the user asks for events positioned in time; follow this guide, then call validate_uml, then generate_uml_image (chat PNG) or generate_uml with output_format html.
---

# design_timeline diagram (uml-mcp plugin `diagram-design`)

**`diagram_type`:** `design_timeline`  
**Backend:** `plugin:diagram-design` (bundled with uml-mcp, on by default)  
**Output formats:** html, svg

Timeline in the diagram-design editorial style: Events positioned in time. Source is one hand-drawn SVG; html or svg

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

Read `uml://examples/design_timeline`: the upstream light example (6 KB), which validates and renders as is. Start a new drawing from `uml://templates/design_timeline`.

## Type guide: Timeline

## Timeline

**Best for:** release history, project milestones, incident timelines, roadmaps, changelog visualizations.

### Layout conventions
- Horizontal hairline baseline across the middle (`stroke-width=1`).
- Tick marks at time boundaries (quarters, months, sprints) with date labels below in the `arrow-label` role.
- Events: small filled circles (`r=4`) on the baseline. Labels alternate above and below to prevent collision, connected to the circle with a 1px hairline drop.
- Major milestones: `accent` circle (`r=6`) + bold `node-name`-role label.
- Time scale must be honest: if intervals are non-equal, space the circles non-equally. Don't fake linear spacing for aesthetics. Break the axis visibly if a region is too dense.

### Anti-patterns
- Equal-spacing events that aren't equally spaced in time.
- Missing axis labels ("what unit is this?").
- Crowded labels without vertical offset — illegible.

### Examples
- `assets/example-timeline.html` — minimal light
- `assets/example-timeline-dark.html` — minimal dark
- `assets/example-timeline-full.html` — full editorial
