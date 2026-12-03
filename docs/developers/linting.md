---
title: Linting MCP definitions (uml-mcp lint)
description: "uml-mcp lint checks tool, prompt and resource definitions and the effective configuration, inspired by MXCP's linter."
---

# `uml-mcp lint`

LLMs choose and call tools from their descriptions, annotations and schemas.
Weak metadata leads to wrong tool choices, and a wrong `readOnlyHint` gives the wrong
auth scope. `uml-mcp lint` catches both, plus risky configuration, before
deployment. The rules are inspired by [MXCP's linter](https://mxcp.dev/quality/linting/).

```bash
uv run uml-mcp lint                                   # in process; exit 1 on errors
uv run uml-mcp lint --strict --min-grade A --min-score 100 --token-budget 4500   # the CI gate
uv run python scripts/eval_skills_prompts_recipes.py                             # prompts + type skills + recipes
uv run python scripts/build_catalog_sheet.py --validate-only --full              # offline fixture check
# visual (needs Kroki): catalog + PlantUML/Mermaid kinds + recipes/skills/prompts + all themes
uv run python scripts/build_catalog_sheet.py --full
# subsets: --plantuml-kinds --mermaid-kinds --recipes --skills --prompts --themes / --themes-only
uv run uml-mcp lint https://mcp.contoso.com/mcp       # any running server (MCP_LINT_TOKEN for auth)
uv run uml-mcp lint --format json | jq .grade
uv run uml-mcp lint --quiet && echo passed
```

Exit codes follow `mcpx`: `0` passed, `1` failed (errors, `--fail-on warnings`/`--strict`,
grade below `--min-grade`, score below `--min-score`, or over `--token-budget`),
`2` server unreachable.

It runs two layers:

1. **Protocol rules.** It connects like a client (`initialize`, `tools/list`,
   `resources/list`, `prompts/list`, `skills/list`) and applies the
   [MCP Playground grading](https://www.mcpplayground.tech/docs/grading) rules
   used by `mcpx`. It prints a score out of 100 (error −15, warning −5, info −1),
   a grade (A ≥ 90, B ≥ 80, C ≥ 70, D ≥ 60, else F), and a token estimate
   (about 4 characters per token over everything a client loads on connect).
2. **Definition and config rules.** These are MXCP-style checks the wire can't see,
   such as docstring `Args:`, annotations and risky configuration.

CI runs the gate above in the `lint` job. The same results appear in the
admin dashboard's **Lint** tab and at `GET /admin/api/lint`.

## Protocol rules (mcpx-compatible)

| Rule | Severity | Check |
| --- | --- | --- |
| `tool-no-description` | error | Tool has a description |
| `tool-short-description` / `tool-long-description` | warning | 10–500 characters (aim for < 300) |
| `tool-description-is-name` | warning | Description is more than the name |
| `tool-no-schema` / `tool-schema-not-object` | error | `inputSchema` present and of type object |
| `prop-no-description` / `prop-no-type` | warning | Every parameter has a description and a type (`type`, `anyOf`, `$ref`, `enum`, …) |
| `tool-no-required` / `tool-empty-schema` | info | Required parameters declared / tool takes arguments |
| `required-not-in-properties` | error | Every required field exists |
| `tool-name-convention` | info | snake_case or kebab-case |
| `resource-no-name` / `resource-no-description` / `resource-no-mimetype` | warning / warning / info | Resource metadata |
| `prompt-no-description` / `prompt-arg-no-description` | error / warning | Prompt metadata |
| `server-empty` / `server-duplicate-tools` | error | Server exposes something; tool names unique |
| `server-no-name` / `server-no-version` | warning | `initialize` returns name and version |

## Extended protocol rules

These come from the MCP specification (SEP-986 tool names, tool annotations,
structured output) and FastMCP practice (server instructions). They score the same way.

| Rule | Severity | Check |
| --- | --- | --- |
| `tool-name-invalid` | warning | 1–128 chars of `A-Z a-z 0-9 _ - .` (SEP-986, via the MCP SDK validator) |
| `tool-no-title` | info | `title` or `annotations.title` for display |
| `tool-missing-hints` | warning | `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint` declared |
| `tool-no-output-schema` | info | Tool declares a structured-result schema; arrays and other JSON value types are supported |
| `tool-schema-open` | info | `additionalProperties: false`, so argument typos fail fast |
| `tool-too-large` | warning | One tool definition under ~1,500 tokens |
| `server-no-instructions` | warning | `initialize` returns `instructions` that tell agents the workflow |
| `server-duplicate-prompts` / `server-duplicate-resources` / `server-duplicate-skills` | error | Unique prompt names, resource URIs, and skill URIs |
| `skill-no-uri` / `skill-no-name` / `skill-no-description` | error / warning / warning | `skills/list` entry has a URI and YAML frontmatter name and description |

## Documented exceptions

Some findings are deliberate. For example, `list_diagram_types` has only optional
filters, because calling it with no arguments is the useful first call. Record the
exception, with a reason, where the tool is defined:

```python
@mcp_tool(..., lint_ignore={"tool-no-required": "Every parameter is an optional filter; ..."})
```

- **Reporting:** suppressed findings are printed and shown in the console's Quality page
  under "Documented exceptions". They don't count toward the score.
- **Other servers:** when linting a server you don't control, use `--ignore RULE[@TARGET]`,
  for example `--ignore tool-no-required@tool:search`.
- **External grading:** the hosted mcpx grader doesn't know about exceptions, so it may
  score such a tool one point lower.

## Definition and config rules

| Code | Severity | Target | Check |
| --- | --- | --- | --- |
| TOOL002 | warning | tool | Description is at least 40 characters (what it does, when to use it, what it returns) |
| TOOL003 | warning | tool | `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint` are set (read/write auth is derived from `readOnlyHint`) |
| TOOL004 | info | tool | `annotations.title` is set |
| TOOL005 | warning | tool | Declares an `output_schema` |
| TOOL006 | warning | tool | Every parameter has a type annotation |
| TOOL007 | warning | tool | Every parameter is described under `Args:` in the docstring |
| TOOL008 | info | tool | Has a usage example |
| CFG000 | error | auth | Enterprise auth configuration fails to load |
| CFG001 | warning | auth | `resource_url` is not HTTPS |
| CFG002 | warning | audit | Auth is on but the audit trail is off |
| CFG003 | warning | rate_limit | Auth is on but rate limiting is off |
| CFG004 | warning | audit | `include_inputs: full` may store sensitive diagram content |
| CFG005 | error | audit | `file` sink without `audit.file` |
| CFG006 | info | admin | `allow_local_without_auth` is ignored while auth is on |
| CFG007 / CFG008 | error | tools / rate_limit.tools | Unknown tool name (typo would silently do nothing) |
| CFG009 | info | tools | Tool disabled by configuration |
| CFG011 | error | tools.discovery | Discovery mode cannot work: Code Mode without `uml-mcp[code-mode]`, or an unknown `tools.pinned` tool |
| CFG012 | info | tools.discovery | `search` or `code` mode is on: what `tools/list` shows |
| AUTH001 | warning | tool | No `readOnlyHint` and no `tool_permissions` entry, so it defaults to write |
| AUTH002 | warning | auth | `filter_tools_list` is set but auth mode is `none` (no effect) |

## Connect-time surface {#connect-time-surface}

Every client pays for `tools/list`, resources, prompts, and `skills/list` (the diagram
skill's URI, frontmatter, and digest) on connect. Keep the
surface small: workflow tools over many Kroki formats, compacted schemas, and optional
`tools.disabled`. With enterprise auth, `auth.filter_tools_list: true` further shrinks
what **read-only** callers see in `tools/list` (write tools stay callable only with write
scope; calls still get 403). See [MCP tools](../api/tools.md#progressive-discovery).

## Token footprint

Output schemas generated by Pydantic are compacted losslessly at registration
(`mcp_core/tools/tool_decorator.py::compact_schema`: no auto `title`, no
`"default": null`, `type: [X, "null"]` instead of `anyOf`). This cut the footprint
from about 6,460 to about 5,050 tokens at the same grade.

## Local cross-checks (not in CI)

External tools give a second opinion. They need network access, so they run
locally only:

```bash
npx @samsec/mcpx lint https://uml-mcp.vercel.app/mcp --min-grade B --token-budget 6000
mcp-tester conformance http://127.0.0.1:8000/mcp     # cargo install mcp-tester
mcp-tester tools http://127.0.0.1:8000/mcp
```

## Adding a tool

`tests/test_lint.py::test_real_registry_is_strict_clean` fails when a new tool,
prompt or resource introduces an error or warning. Fix the definition rather than
relaxing the test. The fix is usually a longer description, the four annotations,
an `output_schema`, or an `Args:` entry.

## MCP Apps readiness checks

The local rules also cover static checks from the Manufact publishing guide:

| Rule | Severity | Check |
| --- | --- | --- |
| `tool-title-present` | error | Non-empty top-level title, independent of the legacy annotation |
| `tool-hints-invalid` | error | Read-only, destructive and open-world hints are explicit booleans |
| `tool-name-length` | error | Claude's 64-character tool-name limit |
| `tool-text-hidden-characters` | warning | No hidden control characters in tool names or descriptions |
| `claude-code-metadata-length` | warning | Descriptions and server instructions fit 2,048 UTF-8 bytes each |
| `tool-visibility-invalid` | error | Explicit visibility contains `model` and/or `app`, without duplicates |
| `schema-structure-invalid` | error | Nested schema containers and required fields have a valid basic structure |
| `tool-batch-contract-incomplete` | warning | View-linked arrays of objects declare a positive `maxItems` and explicit item properties, required fields and unknown-field policy |
| `view-frame-domains-present` | warning | Nested frame origins require a justification during ChatGPT review |

These checks use the discovery metadata. Schema checks cover basic structure,
not full JSON Schema validation. A score of 100 means no unsuppressed local
findings. It does not establish a Manufact score or directory readiness.
Resource reads, CSP coverage of loaded HTML, OAuth, aggregate result size and
actual client rendering still need runtime checks. Policy review requires
the external reviewer. Review the saved Manufact report for the deployed commit
before requesting another billed checklist run.

The protocol linter checks initialize title, description, website and icon
metadata, UI resource MIME and exact HTTPS domain, consistent view origins,
invocation labels and bounded inline-image schema fields. View descriptions
and CSP origin coverage also need inspection of the resource contents returned
by `resources/read`; this linter currently inspects discovery metadata only.

A static pass does not verify startup, visible diagram labels, downloaded files
or platform policy approval. Run `tests/prompts/mcp_apps_plugin_acceptance_test.md`
for those checks. Mark cases that cannot be inspected UNVERIFIED. Historical
deployment failures need their original runtime traceback; a currently running
server does not supply that missing evidence.
