# Status

_Last updated: 2026-09-25 (branch `claude/lint-100-real-tests`)_

| Area | State |
| --- | --- |
| Version | 1.4.0 (`pyproject.toml`, Helm `appVersion`, server cards) |
| Python | 3.12 baseline, 3.15 in the CI matrix / Docker image; `.python-version` 3.14 for Vercel |
| Tests | 805 passed, 0 skipped with a local Kroki (`-m docker` real-stack test run separately) · agent, smoke, 37-type catalog and admin playground checked on fake/local/public Kroki · 14 vitest tests |
| Lint | ruff, ty clean · `uml-mcp lint`: grade A, 100/100, ~4,118 tokens, 1 documented exception (gate: A, 100, ≤ 4,300) |
| mcp-tester 0.8.0 | conformance 18/20 (GET SSE 405 in stateless mode and foreign-Origin CORS are by design) |
| mcpx | cannot run here: sandbox blocks mcpplayground.tech; `uml-mcp lint` applies the same rules offline |
| Docs | `mkdocs build --strict` clean |
| Conformance (MCP 2026) | 38 of 40 scenarios pass against the app plus the suite's fixtures (see blocked item) |
| Local CI (`act`) | lint ✅ · test ✅ 755 passed (browser/helm installs and artifact upload skipped under act) · frontend ✅ |
| Public endpoint | https://uml-mcp.vercel.app/mcp, auth off by design |

## Known issues

- kroki.io is unreachable from the sandbox proxy (403), so the `public` Kroki tier skips there; a local Kroki in Docker (`docker compose --profile kroki-extra up -d`) covers every type.
- `actions/upload-artifact@v7` can't run under `act` (no compatible artifact server); the step is skipped with `!env.ACT` in `ci.yml` and `build.yml`.
- `act` on Windows (Docker Desktop): use `-P ubuntu-latest=catthehacker/ubuntu:act-latest --env UV_PROJECT_ENVIRONMENT=/tmp/uv-venv` from a normal clone (a `git worktree` has no usable `.git` in the container). Copy mode drops the exec bit and the `.git` directory, so pick the flags per job:
  - `-j test` needs `--bind`; without it `mkdocs build --strict` aborts on the git-revision-date plugin warning (787 passed, docs, server card and FastAPI smoke test all pass with `--bind`).
  - `-j lint` must run **without** `--bind`: Docker Desktop reports every bind-mounted file as executable (ruff `EXE002` on ~170 files), while copy mode reports 7 false `EXE001` shebang errors (git has them `100755`). Everything else in `lint` passes; use WSL or Linux for a fully clean run.
