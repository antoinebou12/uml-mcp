"""Run the plugin smoke prompts' call plans with a real MCP client.

Automates the two paste-in prompts so they can run against a local or deployed server
without a chat model:

* ``tests/prompts/all_interactive_plugins_smoke_test.md`` (``--prompt plugins``)
* ``tests/prompts/diagram_design_smoke_test.md`` (``--prompt design``)

::

    uv run python server.py --transport http --port 8766          # another terminal
    uv run python scripts/run_prompt_smoke.py --url http://127.0.0.1:8766/mcp
    uv run python scripts/run_prompt_smoke.py --prompt design      # in-process server
    uv run python scripts/run_prompt_smoke.py --discovery code     # through Code Mode

The calls are the prompts' own, in their order and batches. Each stage is checked from
the bytes: SVG items must parse and show their sources' labels where the prompt names
them, PNGs must decode, HTML items must succeed, and the invalid sources must return the
documented diagnostics. ``--discovery search`` routes every call that is not listed
through ``call_tool`` and ``--discovery code`` through Code Mode's ``execute``, as an
agent would on a server with ``tools.discovery`` set; ``tools/list`` must then show
only that mode's tools. What a chat client judges by eye (colours, the viewer) is out
of scope. Prints one line per call and each prompt's verdict line
(``ALL_PLUGIN_SMOKE_TEST`` / ``DIAGRAM_DESIGN_SMOKE_TEST``); exits 0 only when every
verdict is PASS.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import os
import re
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, ClassVar

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mcp_core.quality.render_check import RenderCheckError, check_png, check_svg

PROMPTS = ROOT / "tests" / "prompts"
PLUGINS = PROMPTS / "all_interactive_plugins_smoke_test.md"
DESIGN = PROMPTS / "diagram_design_smoke_test.md"


def _structured(result: Any) -> dict[str, Any]:
    data = getattr(result, "structured_content", None) or getattr(result, "data", None)
    if isinstance(data, dict):
        return data
    import json

    for block in getattr(result, "content", []) or []:
        text = getattr(block, "text", None)
        if text:
            try:
                parsed = json.loads(text)
            except ValueError:
                continue
            if isinstance(parsed, dict):
                return parsed
    return {}


def _text(result: Any) -> str:
    parts = [str(_structured(result))]
    parts += [
        getattr(b, "text", "") or "" for b in getattr(result, "content", []) or []
    ]
    return "\n".join(parts)


def _png(result: Any) -> bytes | None:
    for block in getattr(result, "content", []) or []:
        if getattr(block, "type", "") == "image" and getattr(block, "data", None):
            return base64.b64decode(block.data)
    data = _structured(result).get("content_base64")
    return base64.b64decode(data) if data else None


class RoutedClient:
    """Calls tools the way an agent must under a ``tools.discovery`` mode."""

    LISTED: ClassVar[dict[str, set[str]]] = {
        "search": {"search_tools", "call_tool"},
        "code": {"search", "get_schema", "execute"},
    }

    def __init__(self, client: Any, mode: str) -> None:
        self.client = client
        self.mode = mode
        self.listed: set[str] = set()

    async def check_listing(self) -> list[str]:
        """Problems with ``tools/list`` for this mode (empty when it is right)."""
        names = {t.name for t in await self.client.list_tools()}
        self.listed = names
        if self.mode == "standard":
            return [] if "generate_uml" in names else ["generate_uml is not listed"]
        expected = self.LISTED[self.mode]
        problems = [f"{name} is not listed" for name in sorted(expected - names)]
        if self.mode == "code" and names != expected:
            problems.append(f"extra tools listed: {sorted(names - expected)}")
        if "generate_uml_batch" in names:
            problems.append("generate_uml_batch should sit behind discovery")
        return problems

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if self.mode == "standard" or name in self.listed:
            return await self.client.call_tool(name, arguments)
        if self.mode == "search":
            return await self.client.call_tool(
                "call_tool", {"name": name, "arguments": arguments}
            )
        import json

        code = f"return await call_tool({json.dumps(name)}, {json.dumps(arguments)})"
        return await self.client.call_tool("execute", {"code": code})


class Plan:
    """One prompt's run: records each call and produces its verdict line."""

    def __init__(self, label: str) -> None:
        self.label = label
        self.failures: list[str] = []

    def record(self, name: str, problems: list[str], detail: str = "") -> None:
        status = "FAIL" if problems else "PASS"
        print(f"[{status}] {name}: {'; '.join(problems[:3]) or detail}")
        if problems:
            self.failures.append(f"{name} ({problems[0]})")

    async def call(self, name: str, run: Callable[[], Awaitable[Any]]) -> Any | None:
        """One call, retried once on a dropped connection as the prompts allow."""
        for attempt in (1, 2):
            try:
                return await run()
            except Exception as exc:  # noqa: BLE001 - reported, not raised
                transient = "ECONNRESET" in str(exc) or "closed" in str(exc).lower()
                if attempt == 1 and transient:
                    continue
                self.record(name, [f"{type(exc).__name__}: {str(exc)[:200]}"])
                return None
        return None

    def verdict(self) -> str:
        if not self.failures:
            return f"{self.label}: PASS"
        return f"{self.label}: FAIL - {', '.join(self.failures)[:500]}"

    async def batch(
        self,
        client: Any,
        name: str,
        items: list[tuple[str, str]],
        output_format: str,
        labels: tuple[str, ...] = (),
    ) -> None:
        payload = [
            {"diagram_type": t, "code": code, "output_format": output_format}
            for t, code in items
        ]
        result = await self.call(
            name, lambda: client.call_tool("generate_uml_batch", {"items": payload})
        )
        if result is None:
            return
        out = _structured(result)
        results = out.get("results") or []
        problems = []
        if out.get("error"):
            problems.append(str(out["error"]))
        if len(results) != len(items):
            problems.append(f"{len(results)} results for {len(items)} items")
        for (dtype, _), item in zip(items, results, strict=False):
            if item.get("error"):
                problems.append(f"{dtype}: {str(item['error'])[:160]}")
            elif output_format == "svg" and item.get("content_base64"):
                data = base64.b64decode(item["content_base64"])
                try:
                    # Larger batches carry a small PNG preview instead of SVG bytes.
                    if item.get("mime_type") == "image/png":
                        check_png(data, min_side=16)
                    else:
                        check_svg(data, labels)
                except (RenderCheckError, ValueError) as exc:
                    problems.append(f"{dtype}: {exc}")
        self.record(name, problems, f"{len(results)} {output_format} items")


def _sources(text: str) -> dict[str, str]:
    found = dict(
        re.findall(
            r"^#### (\w+)\n\n```json\n(.*?)\n```", text, re.MULTILINE | re.DOTALL
        )
    )
    if re.search(r"^#### llm_3d\n\nSame JSON as `llm_2d`", text, re.MULTILINE):
        found["llm_3d"] = found["llm_2d"]
    return found


async def run_plugins(client: Any) -> Plan:
    text = PLUGINS.read_text(encoding="utf-8")
    plan = Plan("ALL_PLUGIN_SMOKE_TEST")
    sources = _sources(text)
    batch_a = re.findall(r"^#### (\w+)", text.split("### Batch B")[0], re.MULTILINE)
    batch_b = [
        t for t in re.findall(r"^#### (\w+)", text, re.MULTILINE) if t not in batch_a
    ]
    listed = await plan.call(
        "1 list_diagram_types", lambda: client.call_tool("list_diagram_types", {})
    )
    if listed is not None:
        catalog = _structured(listed)
        missing = [t for t in batch_a + batch_b if t not in catalog]
        plan.record(
            "1 list_diagram_types",
            [f"missing {missing}"] if missing else [],
            f"{len(catalog)} types",
        )
        batch_a = [t for t in batch_a if t not in missing]
        batch_b = [t for t in batch_b if t not in missing]
    step = 2
    for fmt in ("svg", "html"):
        for label, types in (("A", batch_a), ("B", batch_b)):
            await plan.batch(
                client,
                f"{step} batch {label} {fmt}",
                [(t, sources[t]) for t in types],
                fmt,
            )
            step += 1
    for theme in ("light", "dark"):
        name = f"{step} generate_uml_image stack_diagram {theme}"
        result = await plan.call(
            name,
            lambda theme=theme: client.call_tool(
                "generate_uml_image",
                {
                    "diagram_type": "stack_diagram",
                    "code": sources["stack_diagram"],
                    "theme": theme,
                },
            ),
        )
        if result is not None:
            plan.record(name, *_png_problems(result))
        step += 1
    invalid = re.search(r'```json\s*(\{"title":"broken".*?\})\s*```', text, re.DOTALL)
    expected = "links[0].target 'missing': no such node"
    assert invalid, "invalid d3_force source not found"
    await _invalid(
        client,
        plan,
        f"{step} validate_uml d3_force",
        "d3_force",
        invalid.group(1),
        [expected],
    )
    return plan


def _png_problems(result: Any) -> tuple[list[str], str]:
    data = _png(result)
    if not data:
        return [f"no image in result: {_text(result)[:160]}"], ""
    try:
        width, height = check_png(data)
    except RenderCheckError as exc:
        return [str(exc)], ""
    return [], f"PNG {width}x{height}"


async def _invalid(
    client: Any, plan: Plan, name: str, dtype: str, code: str, expected: list[str]
) -> None:
    result = await plan.call(
        name,
        lambda: client.call_tool(
            "validate_uml",
            {"diagram_type": dtype, "code": code, "output_format": "svg"},
        ),
    )
    if result is None:
        return
    text = _text(result)
    missing = [e for e in expected if e not in text]
    plan.record(
        name,
        [f"diagnostic missing: {m!r}" for m in missing],
        f"{len(expected)} expected diagnostics returned",
    )


async def run_design(client: Any) -> Plan:
    text = DESIGN.read_text(encoding="utf-8")
    plan = Plan("DIAGRAM_DESIGN_SMOKE_TEST")
    batches = [
        re.findall(r"`(\w+)`", block)
        for block in re.findall(
            r"^### Batch \d\n\n((?:- `\w+`\n)+)", text, re.MULTILINE
        )
    ]

    def source(name: str) -> str:
        match = re.search(
            rf"^### {name}\n\n```svg\n(.*?)\n```", text, re.MULTILINE | re.DOTALL
        )
        assert match, name
        return match.group(1)

    shared, invalid = source("Shared source"), source("Invalid source")
    listed = await plan.call(
        "1 list_diagram_types",
        lambda: client.call_tool(
            "list_diagram_types", {"backend": "plugin:diagram-design"}
        ),
    )
    if listed is not None:
        catalog = _structured(listed)
        expected = [t for group in batches for t in group]
        missing = [t for t in expected if t not in catalog]
        plan.record(
            "1 list_diagram_types",
            [f"{len(missing)} missing, first {missing[:3]}"] if missing else [],
            f"{len(catalog)} design types",
        )
        batches = [[t for t in group if t not in missing] for group in batches]
    step = 2
    for fmt in ("svg", "html"):
        for index, group in enumerate(batches, 1):
            await plan.batch(
                client,
                f"{step} batch {index} {fmt}",
                [(t, shared) for t in group],
                fmt,
                labels=("Request", "Focal service"),
            )
            step += 1
    name = f"{step} generate_uml_image design_quadrant"
    result = await plan.call(
        name,
        lambda: client.call_tool(
            "generate_uml_image", {"diagram_type": "design_quadrant", "code": shared}
        ),
    )
    if result is not None:
        plan.record(name, *_png_problems(result))
    expected = re.search(r"```text\n(.*?)\n```", text, re.DOTALL)
    assert expected
    await _invalid(
        client,
        plan,
        f"{step + 1} validate_uml design_flowchart",
        "design_flowchart",
        invalid,
        expected.group(1).splitlines(),
    )
    return plan


async def main_async(
    url: str | None, prompts: list[str], discovery: str = "standard"
) -> list[Plan]:
    from fastmcp import Client

    if url:
        client: Any = Client(url, timeout=180)
    else:
        os.environ.setdefault("USE_REAL_FASTMCP", "1")
        os.environ.setdefault("MOCK_FASTMCP", "0")
        if discovery != "standard":
            os.environ["MCP_TOOL_DISCOVERY"] = discovery
        from mcp_core.core.server import get_mcp_server

        client = Client(get_mcp_server())
    plans = []
    async with client:
        routed = RoutedClient(client, discovery)
        listing = Plan(f"TOOL_DISCOVERY_{discovery.upper()}")
        listing.record("tools/list", await routed.check_listing(), discovery)
        plans.append(listing)
        for prompt in prompts:
            print(f"== {prompt}")
            plans.append(
                await (run_plugins if prompt == "plugins" else run_design)(routed)
            )
    return plans


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--url", help="MCP endpoint (default: in-process server)")
    parser.add_argument(
        "--prompt",
        choices=("plugins", "design", "all"),
        default="all",
        help="which prompt",
    )
    parser.add_argument(
        "--discovery",
        choices=("standard", "search", "code"),
        default="standard",
        help="call tools as tools.discovery requires (in-process server: sets it)",
    )
    args = parser.parse_args(argv)
    prompts = ["plugins", "design"] if args.prompt == "all" else [args.prompt]
    plans = asyncio.run(main_async(args.url, prompts, args.discovery))
    for plan in plans:
        print(plan.verdict())
    return 0 if all(not p.failures for p in plans) else 1


if __name__ == "__main__":
    raise SystemExit(main())
