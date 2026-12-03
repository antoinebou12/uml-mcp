---
name: design_venn
description: >-
  Draws a Venn as editorial SVG for uml-mcp (diagram_type=design_venn, bundled plugin diagram-design). Use when the user asks for overlap between sets; follow this guide, then call validate_uml, then generate_uml_image (chat PNG) or generate_uml with output_format html.
---

# design_venn diagram (uml-mcp plugin `diagram-design`)

**`diagram_type`:** `design_venn`  
**Backend:** `plugin:diagram-design` (bundled with uml-mcp, on by default)  
**Output formats:** html, svg

Venn in the diagram-design editorial style: Overlap between sets. Source is one hand-drawn SVG; html or svg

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

Read `uml://examples/design_venn`: the upstream light example (3 KB), which validates and renders as is. Start a new drawing from `uml://templates/design_venn`.

## Type guide: Venn

## Venn / Set Overlap

**Best for:** intersection of concepts/domains, shared attributes between categories, "where A meets B", ikigai-style frames (desirable × feasible × viable).

### Layout conventions
- **Prefer 2 or 3 circles.** Avoid 4+ (unreadable — use a matrix instead).
- Circle stroke: 1px hairline, color per-set (ink, muted, soft).
- Circle fill: very low-opacity tint — `ink @ 0.04` for the ink set, `muted @ 0.05` for the muted one. Tints compound naturally in overlap regions.
- Radii: equal when sets are comparable in size; proportional when sets are meaningfully different. Don't fake equal sizes for aesthetics.
- **Set labels** placed outside the circle, NEVER crossing the stroke. `node-name` role 12–14px 600 for the set name, optional `sublabel` role 9px.
- **Intersection labels** placed inside the overlap region, `node-name` role 12px 600, centered. For small overlaps, use a leader line to a label in clear space.
- **Coral accent** on the ONE focal intersection — the "sweet spot". Either an `accent` label stroke OR a clipPath-bounded `accent @ 0.10` fill tint.
- Circle centers and radii divisible by 4.

### Anti-patterns
- Unlabeled regions — reader can't tell which set is which.
- Circles that don't overlap when overlap is the point.
- Equal-sized circles when sets are obviously different (dishonest).
- Coral on multiple overlap regions (focal signal dies).
- Labels sitting on top of circle strokes (illegible).
- 4+ circles where 2–3 would do.

### Examples
- `assets/example-venn.html` — minimal light
- `assets/example-venn-dark.html` — minimal dark
- `assets/example-venn-full.html` — full editorial
