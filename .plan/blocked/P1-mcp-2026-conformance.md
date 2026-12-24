# MCP 2026-07-28 conformance gaps

- **Priority:** P2   **Size:** S
- **Blocked on:** the MCP SDK (accepts a request without `clientInfo`; reports `serverInfo` in `_meta`, where the suite wants it at the top level). The third gap is deliberate: FastMCP inlines `$defs` in tool schemas for clients that cannot follow `$ref`.
- **State (2026-12-23):** 38 of 40 scenarios pass. Most earlier failures were missing `test_*` fixtures, not protocol gaps; `tests/mcp_conformance_server.py` now adds them to the real app for CI.
- **CI:** the two failing scenarios, `server-stateless` and `json-schema-2020-12`, are listed in `tests/mcp-2026-expected-failures.yml`. CI fails on any other failure, or when a listed scenario starts passing. The live site has its own list, because the fixtures are never deployed.
- **Unblock:** an MCP SDK release that rejects a missing `clientInfo`, or a conformance release that relaxes these checks.
