# MCP 2026-07-28 conformance gaps

- **Priority:** P1   **Size:** L
- **Blocked on:** FastMCP support for draft features (input-required results, v2 routing headers). 43/84 pass; identical on `main`.
- **CI:** the failing scenarios are listed in `tests/mcp-2026-expected-failures.yml`, so CI fails only on a new failure or when a listed scenario starts passing.
- **Unblock:** fastmcp-slim release implementing SEP input-required results; then re-run `.github/workflows/mcp-2026-conformance.yml` and `mcp-tester conformance --dual-run`.
