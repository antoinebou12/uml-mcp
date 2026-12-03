---
name: design_event_modeling
description: >-
  Draws a Event modeling as editorial SVG for uml-mcp (diagram_type=design_event_modeling, bundled plugin diagram-design). Use when the user asks for commands, resulting events, and read models across ordered stages; follow this guide, then call validate_uml, then generate_uml_image (chat PNG) or generate_uml with output_format html.
---

# design_event_modeling diagram (uml-mcp plugin `diagram-design`)

**`diagram_type`:** `design_event_modeling`  
**Backend:** `plugin:diagram-design` (bundled with uml-mcp, on by default)  
**Output formats:** html, svg

Event modeling in the diagram-design editorial style: Commands, resulting events, and read models across ordered stages. Source is one hand-drawn SVG; html or svg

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

Read `uml://examples/design_event_modeling`: the upstream light example (8 KB), which validates and renders as is. Start a new drawing from `uml://templates/design_event_modeling`.

## Type guide: Event modeling

## Event modeling

**Best for:** showing how commands, resulting domain events, and read models relate across ordered business stages. Use it when the supplied scenario names those elements and their links. The horizontal axis is scenario order unless timestamps or durations are supplied. An illustrative example must say so.

**Not this type:** Use [Sequence](../design_sequence/SKILL.md) for actor lifelines, message calls, and replies in temporal order. Use [Data flow](../design_data_flow/SKILL.md) for movement or transformation between systems when commands and resulting events are not the question. Use [Timeline](../design_timeline/SKILL.md) for dated occurrences without command and projection roles. Do not infer an event store, broker, or persistence mechanism from this view.

Keep the shipped SVG static: place each paper rectangle behind its own labels, use explicit house ink and readable text, and keep page styles off SVG marks. The verifier checks this bounded layout; the browser render gate checks the shipped pages. Draw each typed arrow with visible, nonzero straight path segments.

### Layout grammar

- Arrange numbered stages left to right. Align **Command**, **Event**, and **Read model** in three fixed horizontal lanes. Within each stage, the command sits above the resulting event, and the read model sits below it.
- A command is an intent/request, named as an imperative. An event is a fact that occurred, named in past tense. A read model is a view or projection, not another event. Show each role explicitly in text and metadata.
- Draw a directed `emits` link from command to event and a directed `projects` link from event to read model. The diagram claims these links only when supplied by the source. If a link is unknown, label the gap; do not silently connect unrelated marks.
- Stage order does not encode elapsed time. Do not space stages proportionally to time without a measured axis. If a stage branches, split the scenario or use [Flowchart](../design_flowchart/SKILL.md) for the decision.

#### Machine-readable contract

Put `data-diagram-type="event-modeling"` on the accessible SVG. Each stage is a group with `data-event-stage="STAGE-ID"`, a unique ID, `data-stage-order` starting at `1`, and `data-diagram-role="timeframe"`. Each role node has `data-event-kind="command|event|read-model"`, a unique `data-event-id` printed in the node, and a matching `data-diagram-role`. Each link has `data-diagram-role="event-link"`, `data-event-rel="emits|projects"`, `data-from`, and `data-to` pointing to IDs in that stage. `scripts/verify-event-modeling.py` checks this structural contract for the shipped examples; it does not establish that an illustrated business event happened.

### Complexity budget

- At most six stages. The overview uses one command, one event, and one read model per stage. Split richer scenarios into overview and detail views instead of shrinking labels.
- At most two accent uses. The event and link labels must carry meaning without color.

### Anti-patterns

- Commands and events in the same lane, or an event named as a future instruction.
- A left-to-right stage layout presented as measured duration.
- A read model shown as proof of persistence, delivery guarantee, or test coverage.
- A generic producer-broker-consumer flow renamed as event modeling with no commands or projections.

### Examples

- `assets/example-event-modeling.html` — minimal light, illustrative three-stage scenario.
- `assets/example-event-modeling-dark.html` — the same scenario on the dark skin.
- `assets/example-event-modeling-full.html` — full editorial page with reading notes.
