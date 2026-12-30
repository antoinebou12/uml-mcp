# Changelog

All notable changes to UML-MCP are recorded here, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/). Dates are the day the GitHub release was published.
No 1.1.x or 1.2.x versions were ever tagged: 1.0.1 was followed by 1.3.0. The `v1.4.1` tag still
reports version 1.4.0; its changes are listed under 1.5.0, the first version published to PyPI.

## [Unreleased]

### Fixed

- Crowded D3 architecture, topology and state machine diagrams no longer draw arrows through
  boxes. The arrow router gave up on hard routes and drew a plain line instead; it now carries
  on with a quicker search.

### Changed

- Large plugin diagrams render much faster: an architecture with 150 boxes in about 2 seconds
  instead of more than 100, a state machine with 150 states in 3 instead of 16, a schema with
  150 tables in 1 instead of 6, and a force graph with 100 nodes in 1.5 instead of 3.5. The
  bundled examples look exactly the same.
- Plugins load faster: the installed packages are read twice at startup instead of 14 times.
- Dependencies: FastMCP 4.2.12, Typer 0.32.0, python-dotenv 1.2.5, Kroki 0.39.0 in the Helm
  chart, and Vite, Radix UI, Lucide and IBM Plex 6 in the admin console. Its fonts now ship as
  WOFF2 only.

## [1.5.0] - 2026-12-24

### Added

- Hosted admin login: a new sign-in page in the console's own style, with dark mode and a small
  diagram that fills in as the fields are completed. A failed sign-in keeps the typed email.
- MCP 2026 conformance runs against the real app plus the suite's own fixtures, and CI fails on
  any gap that is not listed. 38 of 40 scenarios pass, up from 13.
- `generate_uml`, `generate_uml_image` and `generate_uml_batch` also carry ChatGPT's
  `openai/outputTemplate` alias for the viewer, next to the standard `ui.resourceUri`.
- MCP Apps viewer: **Ask assistant** sends a requested change with the current source, unsaved
  edits included; re-renders are kept as versions you can step through, and a failed render
  offers **Restore last good version**.
- MCP Apps viewer: zoom keeps the point under the cursor in place, two fingers pinch, and arrow
  keys pan the focused canvas.
- `generate_uml_image` opens a preview by default. Pass `editable=true` to
  start in the editor, or omit `code` for a template. Switch between Diagram
  and Source without discarding a draft. The browser builder at `/builder`
  supports WebMCP and the same plugins as the MCP Apps viewer.
- `download_diagram` adds JPEG, Base64 SVG, renderer-specific text and TSX,
  and a raster PDF fallback for SVG diagrams. Updated both tool fingerprints.
- Every interactive diagram page has the same controls, from one shared helper
  (`mcp_core/plugins/interact.py`): zoom buttons, Fit and Reset, drag/wheel/pinch, the `+` `-`
  `0` and Esc keys, a **Show** menu and clickable legends that hide categories and collapse
  groups (no dangling edges), hover highlights with a tooltip, a Screenshot of the current view,
  and SVG, PNG or HTML export. The HTML export reopens offline with the same state. The
  `architecture` page gains pan/zoom. See `docs/plugins/interactivity.md`.
- The interactive helper takes `foldAt` (where a group's ± button goes), `fitMode: 'width'` for
  tall drawings and a per-view `scope`/`setScope` for pages with several drawings. Its ± buttons
  keep a usable size when zoomed out, and hover pauses while a node is dragged. The C4, D3,
  statechart and timeline pages use these in place of their own workarounds.
- `tools.discovery` (`MCP_TOOL_DISCOVERY`): `search` lists only `tools.pinned` plus
  FastMCP's BM25 `search_tools`/`call_tool` (about 4,300 instead of 19,000 characters at
  connect); `code` turns on FastMCP Code Mode (`search`, `get_schema`, `execute` in the Monty
  sandbox, `uml-mcp[code-mode]`), so one `execute` can validate and render several diagrams.
  `uml-mcp lint` adds CFG011/CFG012, and `scripts/run_prompt_smoke.py --discovery` replays
  both smoke prompts through each mode.
- `uml-mcp tools fingerprint [--check FILE | --write FILE]`: SHA-256 per tool of its key and
  input schema, published for the default configuration in
  `docs/reference/tool-fingerprints.json` and checked by the test suite.
- Diagram Design plugin (`diagram-design`, bundled and on by default): the 54 editorial visual
  types of [diagram-design](https://github.com/cathrynlavery/diagram-design) by Cathryn Lavery
  (MIT), each its own `design_*` diagram type. The agent draws one SVG from the type's skill,
  built from the upstream type reference, and a house-style guide
  (`skill://uml-mcp-guides/diagram-design/SKILL.md`). `validate_uml` rejects scripts,
  `foreignObject`, event handlers, remote assets, entities, shadows and a missing `viewBox`,
  `<title>` or `<desc>`, one message each; output is SVG, PNG or a static editorial page. Every
  upstream example is vendored as the type's example (`scripts/vendor_diagram_design.py`).
- README and docs gallery of the 54 Diagram Design types (`docs/assets/diagram-design/`), regenerated
  with `uv run python scripts/build_interactive_gallery.py`.
- `uml://examples` points to `uml://examples/{diagram_type}` for examples over 8 KB instead of
  inlining them.
- README gallery of all 37 Kroki catalog types (`docs/assets/kroki/`), regenerated with
  `uv run python scripts/build_kroki_gallery.py`.
- Offline PlantUML fallback via local `plantuml.jar` (Java 11+): when Kroki fails for a
  PlantUML-family diagram, UML-MCP prefers a JAR on `PLANTUML_JAR_PATH` or
  `vendor/plantuml/plantuml.jar` before the HTTP PlantUML server. Download with
  `uv run python scripts/download_plantuml_jar.py`. Responses report
  `source: plantuml_jar`. Claude Desktop `.mcpb` exposes optional JAR and Java paths
  (inspired by the ChistokhinSV fork).
- Database schema plugin (`schema`, bundled and on by default): the `db_schema` type draws an
  ER diagram from SQL DDL (`CREATE TABLE` in Postgres, MySQL or SQLite dialects, read by a small
  dependency-free parser) or JSON tables. Table cards show keys, links, `null` and `UQ` badges;
  crow's-foot relationships attach at the exact column rows; tables are layered by foreign-key
  direction with groups as tinted containers and join tables marked `M:N`. `validate_uml` lists
  every unknown table or column and duplicate with its line. The HTML page focuses a table and
  its joins, traces a column's key path on hover, searches tables and columns, and exports SVG,
  PNG and HTML.
- Dependency graph plugin (`deps`, bundled and on by default): the `dependency_graph` type reads a
  `package.json`, `package-lock.json` (v2/v3), `pyproject.toml` (PEP 621, dependency groups,
  Poetry), `requirements.txt` or `uv.lock`, detected from the text, or a JSON graph, with the
  standard library only and no network. The SVG is a layered tree from the project to its
  deepest dependency, coloured by kind (runtime, dev, optional, peer), with licence badges and
  packages in several versions flagged. The page collapses subtrees, searches, hides dev or
  optional dependencies, switches to a force graph, highlights the path to the selected package,
  opens a detail card with **Open documentation** on PyPI or npm, and exports SVG, PNG and HTML.
  Large lock files are cut to `plugins.settings.deps.max_nodes` (300) with a notice.
- Statechart plugin (`uml-mcp-plugin-statechart`, bundled and on by default): the
  `state_machine` type draws XState-like JSON as a statechart, with compound states as
  containers, parallel regions split by dashed lines, initial dots, final double circles, history
  `H` badges and `EVENT [guard] / actions` labels on orthogonal arrows routed around the states.
  The HTML page is a simulator: it highlights the active states, offers a button (and a clickable
  label) for every enabled event, one per guarded alternative, animates each step, enters
  compound, parallel and history states and fires `onDone`, and keeps a step log with Undo and
  Reset; a click on a state opens its entry and exit actions, events and description. Validation
  names the state path of every problem; unreachable states come back from `validate_uml` as
  warnings, through a new optional `warnings()` renderer hook.
- Agent trace plugin (`trace`, bundled and on by default): the `agent_trace` type draws an agent
  run as a waterfall of user, LLM, tool, retrieval, sub-agent, guardrail, memory, reply and error
  steps on a time axis, nested under their parent, with durations, tokens, cost, errors and
  retries and a summary header (`svg`). The `html` page adds a flow view, folding sub-agents, a
  detail card per step (input and output as plain text, retrieved documents with scores, Open
  documentation for known models and tools), the critical path, light and dark, and SVG, PNG
  and HTML export. Sources are `steps` JSON or OpenTelemetry spans with GenAI attributes.
- C4 model plugin (`c4`, bundled and on by default) with the `c4_model` type: one JSON model of
  people, software systems, containers and components. The SVG draws the chosen level in C4
  notation (person shapes, grey external systems, containers inside the system boundary,
  database cylinders, queue pipes, labelled relations with their technology, a legend). The
  HTML page drills from context to containers to components with breadcrumbs back up, lifts
  relations to the level on screen and merges them, opens a detail card per element with
  **Open documentation** for its `service`, picks a top-down or left-right layout to fit the
  frame, and exports the current level as SVG, PNG or HTML. The Kroki `c4plantuml` type is
  unchanged.
- Timeline plugin (`timeline`, bundled and on by default): project timelines and product
  roadmaps from JSON lanes and items with ISO dates, months or quarters. The static SVG draws a
  time axis with automatic ticks, labelled swimlanes, task bars with progress and status colour,
  phases as translucent bands, milestone diamonds, release flags, dependency arrows from end to
  start, a dashed today line and a legend. The page zooms between quarters, months, weeks and
  days (wheel, pinch, buttons), pans, filters by lane, owner and status, opens a detail card
  with the item's dependency chain highlighted and an **Open link** button, and exports SVG,
  PNG or HTML. Validation names the item for bad dates, an end before its start, unknown lanes
  or dependencies and cycles.
- D3 plugin redesign. Boxes take the silhouette of their kind (database cylinders, queue pipes,
  slanted functions, chamfered gateways, security shields, user pills), the tile shows the
  service glyph or software logo, and the cloud provider is a corner logo badge (each logo written
  once and reused). Clicking a box or force node opens a detail card with its connections and
  **Open documentation**: a node's own `docs` link, or the official docs of its service (AWS,
  Azure, Google Cloud, Kubernetes, common software), opened through the host (`ui/open-link`)
  in the MCP App. Force nodes take a `service` for an icon in the circle. Pages open fitted to
  their frame and drop their own title and zoom box inside the viewer.
- LLM visualizer: the flow layout places each layer by its depth in the graph, so parallel
  branches share a column. A VAE's mean and log-variance heads now stack between the encoder
  and the sampled z, with curved edges fanning out and merging, in 2D, the static 3D SVG and the
  interactive 3D scene. A role in a layer's name (encoder, decoder, latent, mean μ, log σ²) wins
  over a vague `type` such as `dense`; small shapes carry their name underneath; edge labels have
  a halo; the default title is "Model architecture"; in a narrow chat frame the layer list hides
  and labels scale with the zoom.
- LLM visualizer cards carry a glyph for their kind (token chips, embedding matrix, causal
  attention mask, FFN, norm curve, ⊕, router diamond, experts, memory cylinder, logits bars),
  shared by the SVG and the interactive page; grid skip edges such as a residual path loop
  around the stack, and edge labels sit beside their arrows.
- LLM visualizer: encoders and decoders are funnels in 3D too, narrowing and widening along the
  flow in the interactive scene and in a new static oblique SVG with one label row. Sources may use
  `name`/`type` for `label`/`kind`, a missing kind is inferred from the layer's id and label, and a
  source with encoder, decoder, latent or vector layers gets the flow layout by default. The
  `llm_2d`/`llm_3d` skills and guide gained a recipes table (autoencoder, VAE, GAN, transformers).
- Optional MCP background tasks for `generate_uml`, `generate_uml_image` and
  `generate_uml_batch` (`uml-mcp[tasks]`, `tasks.enabled`, off by default). Supported clients get
  a task handle to poll; others still get foreground results. `uml-mcp lint` rejects tasks on
  Vercel and Redis backends without `FASTMCP_TASKS_ENCRYPTION_KEY`. With enterprise auth on, the
  verified caller (hashed key, no bearer token) becomes the task owner.
- An experimental `architecture` renderer, off by default: tiles at explicit positions, vendor
  groups and orthogonal edges with optional `via` corridors, exported as HTML or React TSX
  (`tsx` output format). Embedded SVG icons are checked for active content.

### Changed

- Every Python, frontend, GitHub Actions, pre-commit and container pin is on its latest release,
  including uvicorn 0.58, FastMCP 4.2.11, Kroki 0.38, PlantUML 1.2026.10 and ty 1.5. TypeScript 7
  stays the separate `typescript-7` alias because typescript-eslint still requires `<6.1`.
- MCP Apps viewer: inline, the wheel and one finger scroll the chat instead of being captured by
  the diagram. Click it, hold Ctrl or ⌘, or go fullscreen to zoom with the wheel.
- `scripts/download_plantuml_jar.py` verifies the SHA-256 of the JAR it downloads.
- The MCP App view no longer requests nested frame domains: interactive plugin pages load in
  their sandboxed frame through `srcdoc` instead of a `blob:` URL, and `frameDomains` is gone
  from the view's CSP.
- `generate_uml_batch` advertises an explicit item schema (required `diagram_type` and `code`;
  optional `output_format`, `theme` and `scale` with their limits; no other fields) and the
  batch size, 1 to `MCP_BATCH_MAX_ITEMS`. Bad items still get a readable error at their index.
  The tool description states that inline previews share one 48k budget.
- `rerender_diagram` gives example values for `diagram_type` and `code`.

- Docs: a new MCP App viewer page (features, plugin pages, clients without MCP Apps,
  publishing readiness), shared options and example prompts on the plugins page, an updated docs
  home, and the compatibility page in the nav. The README is shorter and points to these pages.
- The README shows the MCP App recording as an animated GIF that links to the full video,
  because GitHub does not play videos referenced from repository files.

### Fixed

- MCP Apps viewer: `ui/initialize` sends the required `protocolVersion`, and **Ask assistant to
  fix** sends `ui/message` content as an array, so hosts that validate requests accept both.
- MCP Apps viewer: the host's light or dark theme wins over the desktop's, safe-area insets are
  respected, and panning no longer sends the host a size change per frame.
- Admin console: a Docker daemon that does not answer shows its error on the Kroki page instead of
  failing the request, and a long Docker error wraps instead of making the page scroll sideways.
- Diagram Design examples `process`, `loop` and `dp-integration` rasterised black: the vendor
  script now inlines `:root` CSS custom properties, which resvg does not resolve.

## [1.4.0] - 2026-11-05

Everything merged to `main` since 1.3.2, including the plugin work described below.

### Added

- **Interactive diagrams as plugins.** Four plugins add diagram types that render to a
  standalone HTML page (shown in the MCP App viewer) or a static SVG that also previews as PNG:
  - `d3`: `d3_force`, `d3_architecture`, `d3_topology` and the `d3_catalog` tool, with bounded
    physics, A\*-routed edges and grouped container tracing ([#362](https://github.com/antoinebou12/uml-mcp/pull/362)).
  - `stack-diagram`: `stack_diagram`, an auto-laid-out stack and cloud architecture diagram
    with nested vendor and region groups, 25 built-in glyphs, left-right, right-left, top-down
    and bottom-up flow, and `dark`, `light` and `auto` themes.
  - `archify`: `archify_architecture`, `archify_workflow` and `archify_sequence`, with dashed
    colour-coded containers, a legend, node tags, and `classic`, `blueprint` and `flow`
    presets. Pages support click-to-focus, shift-click shortest path, live edges and a preset
    picker. It reuses the stack-diagram layout engine.
  - `llm-visualizer`: `llm_2d` and `llm_3d` from one JSON source, with a rotatable perspective
    scene, autoencoder and GAN shapes (encoder and decoder trapezoids, bottleneck, vector,
    decision, token), left-right or top-down `flow` layouts, and grouped `N×` containers.
- **Custom diagrams.** Plugins follow one pattern (`uml_mcp.renderers` entry point, JSON source,
  `html` and `svg` outputs, an example and template per type) so you can add your own diagram
  type; see [Plugin author guide](docs/plugins/authoring.md). A plugin capability manifest and a
  common graph interchange model describe what each type can do.
- The d3, stack-diagram, archify and llm-visualizer plugins ship inside the `uml-mcp`
  package and are **on by default**: the new `plugins.bundled` setting (default `true`) loads
  these four renderers from the `uml-mcp` distribution without configuration. Plugin tools
  such as `d3_catalog` stay opt-in, and `bundled: false` restores a strict allow-list. The
  renderers add no connect-time tokens.
- stack-diagram and archify draw the same 28 real brand logos as D3, from an `icon` name or a
  word of the node's name.
- D3's A\* router adds a small cost for running in the lane next to a parallel arrow (in Python
  and in the page's JS router, which stay identical): on a dense 10-node graph, arrows running a
  lane apart fell from about 5,400 px to 630 px with no extra crossings.
- 32 more brand logos (60 in all: Qwen, OpenRouter, LangGraph, LangSmith, LlamaIndex, CrewAI,
  Snowflake, Claude Code, Codex, xAI...), each linked to its exact source file, checked on every
  test run and drawn offline. `tech:anthropic` now draws the Anthropic mark.
- stack-diagram and archify: numbered `step` badges on edges, `autonumber` for sequences, and
  errors that list the known ids for a bad reference.
- Skills: a per-type agent skill for all nine plugin diagram types (example prompt, notation
  tips, a validated example source) and three MCP guides (`stack-diagram`, `archify`,
  `llm-visualizer`) under `skill://uml-mcp-guides/{topic}/SKILL.md`, listed in the workflow skill.
- Smoke-test prompt for every bundled plugin (logos, steps, presets, autonumber, groups, theme,
  MCP App interactions); its sources are validated and rendered by the test suite.
- README rewritten: centred header, project stats, both hosted endpoints (primary and the
  `uml-mcp.antoineboucher.info` mirror), contents, contributing and licence sections.
- D3 draws real brand logos in a white tile on each card for 25 more services (Azure, GitHub,
  Copilot, Vercel, Cloudflare, Microsoft, Gemini, Mistral, DeepSeek, Meta and Llama, Ollama,
  Hugging Face, Groq, Cohere, Perplexity, Bedrock, Vertex AI, LangChain, n8n, MCP, Cursor,
  NVIDIA, Notion), from the MIT-licensed LobeHub icon set, plus a soft card shadow.
- The `ui://uml-mcp/diagram-viewer` resource also sends `_meta["openai/widgetDescription"]`
  on its read contents, which ChatGPT and the Manufact publishing checklist read as the view
  description. It is kept off `resources/list`, so connect-time tokens do not change.
- `architecture` renderer for positioned architecture tiles with vendor groups, as HTML or TSX.
- Interactive MCP App viewer: fit and pan, editable source, batch results with a gallery, theme
  and format re-render, bounded exports, and a self-hosted ChatGPT app submission path.
- MCP completions, resource templates, MRTR elicitation, progressive discovery with per-type
  skills, and the diagram workflow served through the Skills extension ([#366](https://github.com/antoinebou12/uml-mcp/pull/366)).
- `generate_uml_batch` reports progress and per-item logs to clients that ask for them.
- Hosted admin console sign-in with email and password ([#349](https://github.com/antoinebou12/uml-mcp/pull/349)).
- Self-hosted mermaid.ink, in-cluster renderers in the Helm chart, and Mermaid link
  verification in URL-only mode ([#351](https://github.com/antoinebou12/uml-mcp/pull/351), [#352](https://github.com/antoinebou12/uml-mcp/pull/352)).
- MCP Rig black-box test suites for the stdio server ([#341](https://github.com/antoinebou12/uml-mcp/pull/341)).
- Offline chat trace replay and a check that small diagram previews stay sharp.

### Changed

- **`theme` now reaches every plugin.** The MCP App viewer's theme picker and the `theme` tool
  argument are written into a plugin's JSON source, so they work for all plugins and offer
  `light`, `dark` and `auto`. PNG and PDF export are offered for every plugin that renders SVG.
- Connect-time surface cut from about 5,045 to about 4,118 tokens ([#358](https://github.com/antoinebou12/uml-mcp/pull/358)).
- Frontend builds with TypeScript 7 while ESLint stays on TypeScript 6 ([#359](https://github.com/antoinebou12/uml-mcp/pull/359)).
- Docker and CI cover Python 3.15 ([#360](https://github.com/antoinebou12/uml-mcp/pull/360), [#367](https://github.com/antoinebou12/uml-mcp/pull/367)).
- Dependency updates: fastmcp-slim 4.1.4, Pillow 13, python-dateutil 3, Node 26, Kroki 0.34,
  mermaid.ink 17 and others.

### Fixed

- Mermaid: common input mistakes are repaired and Kroki's real syntax errors are reported; a
  hung Kroki Mermaid renderer is skipped instead of waited on ([#357](https://github.com/antoinebou12/uml-mcp/pull/357), [#354](https://github.com/antoinebou12/uml-mcp/pull/354)).
- Viewer: initial payloads are bounded, HTTPS view domains are validated with clear errors,
  oversized previews fall back to safe links, and plugin HTML renders with working file exports.
- Rendering: fonts are bundled, labelled previews keep their resolution, and static SVG colours
  are resolved so raster previews match.
- HTTP: exploit probe paths are rejected before app dispatch.
- Excalidraw and Vega samples now render something ([#355](https://github.com/antoinebou12/uml-mcp/pull/355)).
- Stale `.well-known` discovery files are regenerated, with LF line endings and guard tests.

## [1.3.2] - 2026-09-03

### Added

- Claude Desktop MCPB bundle ([#324](https://github.com/antoinebou12/uml-mcp/pull/324)).
- OI OS intent manifest ([#326](https://github.com/antoinebou12/uml-mcp/pull/326)).
- Opt-in local PlantUML Docker Compose profile ([#325](https://github.com/antoinebou12/uml-mcp/pull/325)).
- Diagrams are returned as inline MCP image content blocks; AG-UI frontend streaming endpoints.
- Output schemas for tools.

### Changed

- Hardened result contracts, rendering, validation and HTTP security ([#316](https://github.com/antoinebou12/uml-mcp/pull/316)):
  CORS and origin validation, an output sandbox, and audit logging.
- Improved advertised tool schemas, with explicit empty `required` arrays ([#319](https://github.com/antoinebou12/uml-mcp/pull/319)).
- Playground links always appear in chat tool results, and Cursor, Copilot and Claude chat
  rendering improved.
- fastmcp-slim 4.0.0, typer 0.27.2, click 8.5.0, python-dotenv 1.2.3, charset-normalizer 3.5.1,
  and `astral-sh/setup-uv` v10.0.1.

### Fixed

- Real FastMCP HTTP startup restored ([#317](https://github.com/antoinebou12/uml-mcp/pull/317)).
- Vercel public Host headers accepted by the FastMCP guard ([#318](https://github.com/antoinebou12/uml-mcp/pull/318)).
- Three stale test assertions repaired ([#323](https://github.com/antoinebou12/uml-mcp/pull/323)).

## [1.3.1] - 2026-08-10

### Added

- Agent discovery for Vercel: robots, sitemap, `Link` headers, markdown and WebMCP ([#127](https://github.com/antoinebou12/uml-mcp/pull/127)).
- MCP 2026 stateless protocol support, cache hints and conformance CI ([#297](https://github.com/antoinebou12/uml-mcp/pull/297)).
- Full Kroki catalog MCP stress test ([#304](https://github.com/antoinebou12/uml-mcp/pull/304)).
- Service status endpoint, new prompts and resources for algorithm and paper explanations, and
  BPMN prompts with an SVG tutorial.
- Smoke tests of the hosted MCP in CD, and validation of the Cursor `mcp.json` in CI.

### Changed

- Python 3.12 and 3.14 in CI, Docker on 3.14 ([#126](https://github.com/antoinebou12/uml-mcp/pull/126)); coverage threshold enforced in test workflows.
- Consolidated dependency bumps ([#177](https://github.com/antoinebou12/uml-mcp/pull/177), [#269](https://github.com/antoinebou12/uml-mcp/pull/269)).
- Star History is now a repository-owned chart ([#307](https://github.com/antoinebou12/uml-mcp/pull/307)).

### Fixed

- Strict Mermaid validation and stress-test accounting ([#305](https://github.com/antoinebou12/uml-mcp/pull/305)).
- CD pipeline: removed a broken publish job and secrets in `if` conditions, and made the
  deploy smoke tests follow the `/mcp` redirect and parse SSE responses.

## [1.3.0] - 2026-04-23

### Added

- Batch diagram generation and a tool that lists supported diagram types.
- Custom Swagger UI and ReDoc endpoints with project branding.
- Strict validation checks for Mermaid and D2 diagrams, plus new settings for batch size and
  rate limits.
- GitHub stars badge and Star History section in the README.

### Changed

- Improved prompting and diagram skills; the `uml-skill` subproject was removed.
- MkDocs theme with consolidated light and dark modes and richer navigation.
- `uv`-driven dependency workflow, with `requirements.txt` checked for consistency in CI
  ([#74](https://github.com/antoinebou12/uml-mcp/pull/74), [#82](https://github.com/antoinebou12/uml-mcp/pull/82), [#99](https://github.com/antoinebou12/uml-mcp/pull/99)).
- Dependencies: cryptography 46.0.7, authlib 1.6.10, anyio 4.13.0, rich 14.3.4,
  cyclopts 4.10.2, certifi 2026.2.25 and others.

## [1.0.1] - 2026-04-14

### Added

- OpenAPI tags for the API documentation and a clearer API structure.
- Theme support in `kroki_encode`.

### Fixed

- TikZ handling: the preamble is stripped before rendering.

## [1.0.0] - 2026-04-13

First tagged release.

### Added

- Configurable `max_code_length` to prevent denial of service from huge diagrams (by @jannahopp,
  [#40](https://github.com/antoinebou12/uml-mcp/pull/40)).
- `MCP_READ_ONLY` mode that disables file-writing tools (by @jannahopp, [#39](https://github.com/antoinebou12/uml-mcp/pull/39)).

### Fixed

- FastMCP v3 compatibility, including the removal of `stateless_http` from the constructor, and
  a Dockerfile that was missing `pip install` ([#41](https://github.com/antoinebou12/uml-mcp/pull/41), [#43](https://github.com/antoinebou12/uml-mcp/pull/43)).
- The missing `read_only` field on `MCPSettings` (by @tangi-vass, [#46](https://github.com/antoinebou12/uml-mcp/pull/46)).
- Stdout pollution that broke the MCP stdio transport (by @tangi-vass, [#44](https://github.com/antoinebou12/uml-mcp/pull/44)).

### Changed

- GitHub Actions and Docker base images updated, and the docs deploy moved to
  `actions/deploy-pages` v5.

[Unreleased]: https://github.com/antoinebou12/uml-mcp/compare/v1.5.0...HEAD
[1.5.0]: https://github.com/antoinebou12/uml-mcp/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/antoinebou12/uml-mcp/compare/v1.3.2...v1.4.0
[1.3.2]: https://github.com/antoinebou12/uml-mcp/compare/v1.3.1...v1.3.2
[1.3.1]: https://github.com/antoinebou12/uml-mcp/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/antoinebou12/uml-mcp/compare/v1.0.1...v1.3.0
[1.0.1]: https://github.com/antoinebou12/uml-mcp/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/antoinebou12/uml-mcp/releases/tag/v1.0.0
