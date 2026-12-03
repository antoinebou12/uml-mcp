# Diagram Design smoke test

Paste this prompt by itself. It is the whole test. Do not open other repository files. If this chat already has results for these calls, reuse them and do not call the tools again.

Finish the call plan before writing the report. A type you never submitted is `FAIL` (procedure incomplete), not `UNVERIFIED`.

## Call plan

Nine calls, in this order. Every item uses `diagram_type` from its batch list and the **Shared source** below as `code`, copied exactly.

1. `list_diagram_types` once with `backend: "plugin:diagram-design"`. It must return all 54 types listed in Batches 1 to 3. A missing type is `FAIL` for that row and is left out of the batches.
2. `generate_uml_batch` once for Batch 1, each item `output_format: svg`.
3. `generate_uml_batch` once for Batch 2, each item `output_format: svg`.
4. `generate_uml_batch` once for Batch 3, each item `output_format: svg`.
5. `generate_uml_batch` once for Batch 1, the same items, `output_format: html`.
6. `generate_uml_batch` once for Batch 2, the same items, `output_format: html`.
7. `generate_uml_batch` once for Batch 3, the same items, `output_format: html`.
8. `generate_uml_image` once, `diagram_type: design_quadrant`, with the shared source. This is the only PNG.
9. `validate_uml` once, `diagram_type: design_flowchart`, `output_format: svg`, with the invalid source at the end. Then stop.

A batch holds at most 20 items, so the 54 types are three batches. A dropped connection (`ECONNRESET`, socket closed) is a transport failure. Retry that one call once, keep the first error verbatim, and do not replace a batch with one call per type.

An HTML result that says the preview loads when the diagram is opened, with no HTML bytes in the message, is `PASS` for the HTML stage. Do not call `generate_uml` to fetch those bytes. Do not call `validate_uml` for the shared source; the batches are its validation. Do not call `download_diagram`; it is App-only.

## How to mark a cell

- `PASS`: that planned call succeeded for every type in the batch. Batch item success counts.
- `FAIL`: an item returned an error. Name the types and quote the first error once.
- `UNVERIFIED`: the call succeeded and this client cannot see the image or the page. Only after the planned call.

## Report

One table with a row per batch, then the PNG line, then the invalid diagnostic in one fence, then one verdict line. No other commentary.

| Batch | Types | Catalog | SVG | HTML |
| --- | --- | --- | --- | --- |

PNG (step 8): `PASS` when an image came back; say whether the two boxes, the arrow and the labels `Request` and `Focal service` are readable, or `UNVERIFIED` when you cannot see it.

Invalid `design_flowchart` (step 9). A useful result names all three problems. The expected diagnostics are:

```text
add a <desc> as a direct child of <svg>: one sentence on what it shows
<script>: scripts are not allowed
<rect onclick>: event handlers are not allowed
```

Verdict, exactly one line:

- `DIAGRAM_DESIGN_SMOKE_TEST: PASS` when all 54 types are in the catalog, every batch item passed SVG and HTML, the PNG came back with readable labels, and the invalid source returned the three diagnostics.
- `DIAGRAM_DESIGN_SMOKE_TEST: FAIL - <types and first failing stage>` when an item errors, a type is missing from the catalog, the invalid source is accepted, or a type was left out of its batch (procedure incomplete).
- `DIAGRAM_DESIGN_SMOKE_TEST: UNVERIFIED - <visual stages>` only when every planned call returned and the remaining gap is what this client cannot see. Skipped calls are `FAIL`, not this line.

## Batches

### Batch 1

- `design_architecture`
- `design_architecture_delta`
- `design_it_state`
- `design_flowchart`
- `design_sequence`
- `design_state`
- `design_er`
- `design_steps`
- `design_timeline`
- `design_git_graph`
- `design_swimlane`
- `design_quadrant`
- `design_radar`
- `design_polar`
- `design_loop`
- `design_nested`
- `design_tree`
- `design_org_chart`
- `design_layers`
- `design_exploded`

### Batch 2

- `design_axonometric_plan`
- `design_venn`
- `design_pyramid`
- `design_bar`
- `design_waterfall`
- `design_treemap`
- `design_heatmap`
- `design_line`
- `design_gantt`
- `design_scatter`
- `design_high_level`
- `design_process`
- `design_medallion`
- `design_data_flow`
- `design_dp_integration`
- `design_dp_security_matrix`
- `design_sankey`
- `design_fishbone`
- `design_wardley`
- `design_kanban`

### Batch 3

- `design_journey`
- `design_service_blueprint`
- `design_deployment`
- `design_dependency`
- `design_uml_class`
- `design_story_map`
- `design_db_schema`
- `design_sbgn`
- `design_requirement_traceability`
- `design_event_modeling`
- `design_unit_grid`
- `design_schedule_network`
- `design_packet_structure`
- `design_procedure_chart`

## Sources

### Shared source

```svg
<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 640 240' role='img'><title>Smoke test</title><desc>Two nodes and one arrow in the house style.</desc><defs><marker id='a' markerWidth='8' markerHeight='6' refX='7' refY='3' orient='auto'><polygon points='0 0, 8 3, 0 6' fill='#4f5d75'/></marker></defs><rect width='640' height='240' fill='#f5f5f5'/><line x1='240' y1='120' x2='392' y2='120' stroke='#4f5d75' marker-end='url(#a)'/><rect x='80' y='90' width='160' height='60' rx='6' fill='#ffffff' stroke='#2d3142'/><text x='160' y='125' text-anchor='middle' font-family='Geist, system-ui, sans-serif' font-size='14' fill='#2d3142'>Request</text><rect x='400' y='90' width='160' height='60' rx='6' fill='rgba(191,69,32,0.08)' stroke='#bf4520'/><text x='480' y='125' text-anchor='middle' font-family='Geist, system-ui, sans-serif' font-size='14' fill='#2d3142'>Focal service</text></svg>
```

### Invalid source

```svg
<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 50'><title>Broken</title><script>alert(1)</script><rect width='100' height='50' onclick='steal()'/></svg>
```
