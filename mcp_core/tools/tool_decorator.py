"""Decorator system for MCP tools."""

from __future__ import annotations

import inspect
import json
import logging
import re
from collections.abc import Callable
from functools import wraps
from typing import Any, TypeVar, cast

from mcp_core.core.chat_packet import build_display_markdown

logger = logging.getLogger(__name__)

_registered_tools: dict[str, dict[str, Any]] = {}

# MIME types we attach to results as inline MCP ``image`` content blocks so that
# image-capable MCP clients (Cursor, Copilot, etc.) render the diagram directly in
# the chat instead of showing a URL. PNG/JPEG are universally rendered; SVG is
# included for clients that support ``image/svg+xml`` content blocks.
IMAGE_CONTENT_MIMES = frozenset({"image/png", "image/jpeg", "image/svg+xml"})

# The viewer's structured result and MCP ImageContent duplicate the image bytes.
# Cap each representation so Claude/ChatGPT keep the initial tool result inline.
MAX_VIEWER_BASE64_CHARS = 48_000
MAX_VIEWER_SOURCE_CHARS = 12_000
MAX_VIEWER_LINK_CHARS = 4_096
_VIEWER_TOOL_NAMES = frozenset(
    {"generate_uml", "generate_uml_image", "rerender_diagram"}
)


def _bounded_viewer_result(result: dict[str, Any]) -> dict[str, Any]:
    """Prepare an intentionally small first Apps result, never truncate base64.

    Render URLs and playgrounds remain usable for oversized diagrams. A plugin
    without a public URL returns a clear note rather than a corrupt inline
    image. This is a transport safeguard, not a rendering failure.
    """
    out = dict(result)
    data = out.get("content_base64")
    if isinstance(data, str) and len(data) > MAX_VIEWER_BASE64_CHARS:
        from mcp_core.apps.preview import compact_preview

        preview = compact_preview(
            data, str(out.get("mime_type") or ""), MAX_VIEWER_BASE64_CHARS
        )
        out["content_base64"] = preview
        if preview:
            out["mime_type"] = "image/png"
            out["preview_resized"] = True
            out["inline_note"] = "Showing a compact PNG preview."
        else:
            out["inline_omitted"] = True
            out["inline_note"] = (
                "Interactive HTML loads on demand in the MCP App. Select HTML or Download there; "
                "HTML bytes are omitted from this initial text result."
                if str(out.get("mime_type") or "").startswith("text/html")
                else "Inline preview unavailable. Open the render link when available."
            )
    code = out.get("code")
    if isinstance(code, str) and len(code) > MAX_VIEWER_SOURCE_CHARS:
        out["code"] = ""
        out["source_omitted"] = True
        out["inline_note"] = (
            str(out.get("inline_note") or "") + " "
            "Diagram source omitted from the initial response due to size; "
            "viewer re-render requires a smaller source."
        ).strip()
    for key in ("url", "playground", "local_path", "display_markdown"):
        value = out.get(key)
        if isinstance(value, str) and len(value) > MAX_VIEWER_LINK_CHARS:
            out[key] = None
    # Rebuild chat markdown only from safe bounded links.
    out.pop("display_markdown", None)
    display = build_display_markdown(out)
    if display and len(display) <= MAX_VIEWER_LINK_CHARS:
        out["display_markdown"] = display
    # Diagnostics and escaped Unicode source also count toward the transport
    # budget. Reserve room for the summary, image block and protocol envelope.
    for key, value in list(out.items()):
        if key not in {"code", "content_base64"} and len(json.dumps(value)) > 4096:
            out.pop(key)
    if len(json.dumps(out)) + len(out.get("content_base64") or "") > 125_000:
        out["code"] = ""
        out["source_omitted"] = True
    return out


def _bounded_batch_result(result: dict[str, Any]) -> dict[str, Any]:
    """Share one inline budget across a batch shown in the viewer gallery.

    Items keep their bytes in order while the total fits the single-result
    budget; later ones drop to links, and the viewer fetches their preview on
    demand through ``rerender_diagram``. Source echo is bounded the same way.
    """
    rows = result.get("results")
    if not isinstance(rows, list):
        return result
    image_budget = MAX_VIEWER_BASE64_CHARS
    needs_thumbnails = (
        sum(
            len(row.get("content_base64") or "")
            for row in rows
            if isinstance(row, dict)
        )
        > image_budget
    )
    source_budget = MAX_VIEWER_SOURCE_CHARS * 2
    bounded: list[Any] = []
    for row in rows:
        if not isinstance(row, dict):
            bounded.append(row)
            continue
        item = dict(row)
        data = item.get("content_base64")
        if (
            needs_thumbnails
            and isinstance(data, str)
            and len(data) > MAX_VIEWER_BASE64_CHARS // max(1, len(rows))
        ):
            from mcp_core.apps.preview import compact_preview

            thumbnail = compact_preview(
                data,
                str(item.get("mime_type") or ""),
                MAX_VIEWER_BASE64_CHARS // max(1, len(rows)),
                max_dimension=160,
            )
            if thumbnail:
                data = item["content_base64"] = thumbnail
                item["mime_type"] = "image/png"
                item["preview_resized"] = True
        if isinstance(data, str) and data:
            if len(data) <= image_budget:
                image_budget -= len(data)
            else:
                # Not "inline_omitted": the image is fine, it just loads on demand.
                item["content_base64"] = None
                item["inline_note"] = "Preview loads when this diagram is opened."
        code = item.get("code")
        if isinstance(code, str) and code:
            if len(code) <= min(source_budget, MAX_VIEWER_SOURCE_CHARS):
                source_budget -= len(code)
            else:
                item["code"] = None
                item["source_omitted"] = True
        for key in ("url", "playground", "local_path"):
            value = item.get(key)
            if isinstance(value, str) and len(value) > MAX_VIEWER_LINK_CHARS:
                item[key] = None
        item.pop("display_markdown", None)
        # Renderer diagnostics must not bypass the batch preview budget.
        for key, value in list(item.items()):
            if key not in {"code", "content_base64"} and len(json.dumps(value)) > 4096:
                item[key] = value[:1000] if isinstance(value, str) else None
        bounded.append(item)
    out = {**result, "results": bounded}
    # Escaped Unicode and per-item links also contribute to the whole result.
    for item in reversed(bounded):
        if len(json.dumps(out)) <= 125_000:
            break
        if isinstance(item, dict):
            for key in (
                "code",
                "content_base64",
                "url",
                "playground",
                "local_path",
                "attempts",
            ):
                item[key] = None
            item["source_omitted"] = True
            item["inline_note"] = (
                "Preview details omitted to keep the batch response small."
            )
    return out


#: Status labels hosts show while a viewer-linked tool runs.
_INVOCATION_LABELS = {
    "generate_uml_batch": ("Rendering diagrams…", "Diagrams rendered"),
}
_DEFAULT_INVOCATION_LABELS = ("Rendering diagram…", "Diagram rendered")

# Tool names that produce a rendered diagram result (used for the compact summary).
_RENDER_TOOL_NAMES = frozenset({"generate_uml", "generate_uml_image"})

F = TypeVar("F", bound=Callable[..., Any])


_SCHEMA_MAPS = ("properties", "$defs", "definitions", "patternProperties")


def compact_schema(schema: Any) -> Any:
    """Lossless token diet for Pydantic JSON Schema sent in ``tools/list``.

    Drops auto-generated ``title`` keys and ``"default": null``, and folds
    ``anyOf: [{type: X}, {type: "null"}]`` into ``type: [X, "null"]``. Every
    client pays these tokens on connect (see ``uml-mcp lint`` token estimate).
    """
    if isinstance(schema, list):
        return [compact_schema(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    out: dict[str, Any] = {}
    for key, value in schema.items():
        if key == "title" and isinstance(value, str):
            continue
        if key == "default" and value is None:
            continue
        if key in _SCHEMA_MAPS and isinstance(value, dict):
            out[key] = {k: compact_schema(v) for k, v in value.items()}
        else:
            out[key] = compact_schema(value)
    any_of = out.get("anyOf")
    if isinstance(any_of, list) and len(any_of) == 2 and {"type": "null"} in any_of:
        other = next(s for s in any_of if s != {"type": "null"})
        if set(other) == {"type"} and isinstance(other["type"], str):
            del out["anyOf"]
            out["type"] = [other["type"], "null"]
    return out


def _normalize_output_schema(output_schema: Any) -> dict[str, Any] | None:
    """Convert a Pydantic model class or mapping to FastMCP's JSON Schema shape."""
    if output_schema is None:
        return None
    if isinstance(output_schema, dict):
        return output_schema
    model_json_schema = getattr(output_schema, "model_json_schema", None)
    if callable(model_json_schema):
        schema = model_json_schema()
        if isinstance(schema, dict):
            return compact_schema(schema)
    raise TypeError(
        "output_schema must be a JSON Schema dict or a Pydantic model class with model_json_schema()"
    )


def _summarize_tool_result(tool_name: str, result: dict[str, Any]) -> str:
    """Build a compact LLM-facing summary without repeating large payload fields."""
    if tool_name in _RENDER_TOOL_NAMES:
        summary = (
            f"Generated {result.get('diagram_type') or 'diagram'} successfully. "
            f"Renderer: {result.get('source') or 'unknown'}. "
            f"Format: {result.get('output_format') or 'unknown'}. "
            f"Render: {result.get('render_ms') if result.get('render_ms') is not None else 'n/a'} ms. "
            f"Cache hit: {bool(result.get('cache_hit'))}."
        )
        display = result.get("display_markdown")
        if not isinstance(display, str) or not display.strip():
            display = build_display_markdown(result)
        if display:
            summary = f"{summary}\n\n{display}"
        saved = result.get("local_path")
        if isinstance(saved, str) and saved:
            # a written file (for example an interactive HTML page) has nothing else to show
            summary = f"{summary}\n\nSaved to: {saved}"
        return summary
    if tool_name == "generate_uml_batch":
        rows = result.get("results") or []
        failures = sum(
            1
            for row in rows
            if isinstance(row, dict)
            and (row.get("error") or row.get("success") is False)
        )
        return f"Processed {len(rows)} diagrams; {failures} failed."
    if tool_name == "validate_uml":
        state = "valid" if result.get("valid") else "invalid"
        diagnostics = result.get("diagnostics") or []
        return f"Diagram is {state}; {len(diagnostics)} diagnostic(s)."
    if tool_name == "list_diagram_types":
        return f"Returned {len(result)} supported diagram type(s)."
    return "Tool completed successfully."


def _client_uses_apps() -> bool:
    try:
        from fastmcp.apps import UI_EXTENSION_ID
        from fastmcp.server.dependencies import get_context, get_http_headers

        # Stateless HTTP sessions may not retain initialize capabilities.
        if get_http_headers().get("x-uml-mcp-viewer") == "1":
            return True
        capabilities = get_context().session.client_capabilities
        return capabilities is not None and UI_EXTENSION_ID in (
            capabilities.extensions or {}
        )
    except (ImportError, RuntimeError, AttributeError):
        return False


def _as_mcp_tool_result(tool_name: str, result: Any) -> Any:
    """Adapt legacy Python return values to first-class MCP structured results."""
    # SEP-2322 MRTR: pass InputRequiredResult (and other non-dict results) through.
    try:
        from mcp.types import InputRequiredResult

        if isinstance(result, InputRequiredResult):
            return result
    except ImportError:
        pass
    if not isinstance(result, dict):
        return result

    if result.get("error"):
        try:
            from fastmcp.exceptions import ToolError
        except (
            ImportError
        ) as exc:  # pragma: no cover - package is required in production
            raise RuntimeError(str(result["error"])) from exc
        raise ToolError(str(result["error"]))

    if tool_name in _VIEWER_TOOL_NAMES:
        result = _bounded_viewer_result(result)
    elif tool_name == "generate_uml_batch":
        result = _bounded_batch_result(result)

    if tool_name in _RENDER_TOOL_NAMES and not result.get("display_markdown"):
        display = build_display_markdown(result)
        if display:
            result = dict(result)
            result["display_markdown"] = display

    try:
        from fastmcp.tools import ToolResult
        from mcp.types import ImageContent, TextContent
    except ImportError:
        # The mock server used in unit tests does not need protocol result objects.
        return result

    apps = _client_uses_apps() and tool_name in (
        _VIEWER_TOOL_NAMES | {"generate_uml_batch"}
    )
    summary = _summarize_tool_result(tool_name, result)
    if apps:
        status = (
            summary
            if tool_name == "generate_uml_batch"
            else "Render response prepared for the MCP App."
        )
        summary = (
            f"{status} The host controls whether the viewer appears. "
            "If it is missing, offer the returned playground link when available. "
            "Repeat the diagram or source only if requested."
        )
    if tool_name == "generate_uml_image" and result.get("editable"):
        from urllib.parse import quote

        from mcp_core.apps.diagram_viewer import diagram_viewer_domain

        kind = quote(str(result.get("diagram_type") or "sequence"), safe="")
        summary += (
            f" Open the starter in a browser: {diagram_viewer_domain()}/builder?type={kind} "
            "(paste your source to continue editing)."
        )
    content: list[Any] = [TextContent(type="text", text=summary)]
    mime_type = str(result.get("mime_type") or "").lower()
    image_data = result.get("content_base64")
    # Prefer raster ImageContent for chat UIs (Cursor/Copilot/Claude); SVG blocks
    # are still attached when present for clients that support image/svg+xml.
    if image_data and mime_type == "image/svg+xml" and not apps:
        from mcp_core.apps.preview import compact_preview

        image_data = compact_preview(
            str(image_data), mime_type, MAX_VIEWER_BASE64_CHARS
        )
        mime_type = "image/png"
    if image_data and mime_type in IMAGE_CONTENT_MIMES and not apps:
        content[0].text = re.sub(
            r"!\[[^\]]*\]\([^\n]+?\)\s*", "", content[0].text
        ).strip()
        content.append(
            ImageContent(type="image", data=str(image_data), mime_type=mime_type)
        )

    meta: dict[str, Any] = {}
    for key in ("render_ms", "cache_hit", "fallback_used", "source"):
        if key in result and result[key] is not None:
            meta[key] = result[key]

    return ToolResult(
        content=content,
        structured_content=result,
        meta=meta or None,
    )


def mcp_tool(
    name: str | None = None,
    description: str | None = None,
    category: str = "default",
    required_params: list[str] | None = None,
    example: str | None = None,
    annotations: dict[str, Any] | None = None,
    output_schema: Any | None = None,
    lint_ignore: dict[str, str] | None = None,
    app: Any | None = None,
) -> Callable[[F], F]:
    """Decorator for registering a function as an MCP tool.

    ``lint_ignore`` documents deliberate exceptions to ``uml-mcp lint`` rules as
    ``{rule: reason}``; they are reported as suppressed, never silently dropped.

    ``app`` is an optional FastMCP ``AppConfig`` (or compatible mapping) that
    links the tool to an MCP Apps ``ui://`` resource via ``_meta.ui``.
    """

    def decorator(func: F) -> F:
        func_name = name or getattr(func, "__name__", "tool")
        func_doc = inspect.getdoc(func) or ""
        func_description = description or (func_doc.split("\n")[0] if func_doc else "")

        sig = inspect.signature(func)
        param_info: dict[str, dict[str, Any]] = {}
        for param_name, param in sig.parameters.items():
            param_type = (
                param.annotation
                if param.annotation is not inspect.Parameter.empty
                else None
            )
            param_default = (
                None if param.default is inspect.Parameter.empty else param.default
            )
            param_info[param_name] = {
                "type": (
                    param_type.__name__
                    if param_type is not None and hasattr(param_type, "__name__")
                    else str(param_type)
                ),
                "required": param.default is inspect.Parameter.empty,
                "default": param_default,
            }

        _registered_tools[func_name] = {
            "function": func,
            "name": func_name,
            "description": func_description,
            "category": category,
            "parameters": param_info,
            "required_params": required_params
            or [p for p, info in param_info.items() if info["required"]],
            "example": example,
            "annotations": annotations or {},
            "output_schema": output_schema,
            "lint_ignore": dict(lint_ignore or {}),
            "app": app,
            "return_type": (
                sig.return_annotation
                if sig.return_annotation is not inspect.Parameter.empty
                else None
            ),
        }
        return cast(F, func)

    return decorator


# Prefer chat-critical tools early so clients with tool-list limits still see them.
TOOL_PREFERRED_ORDER = (
    "list_diagram_types",
    "generate_uml",
    "generate_uml_image",
    "validate_uml",
    "generate_uml_batch",
    "rerender_diagram",  # app-only; hosts hide from the model via visibility
)


def iter_tools_in_preferred_order(
    tools: dict[str, dict[str, Any]],
) -> list[tuple[str, dict[str, Any]]]:
    """Sort tool registry items for registration and discovery payloads."""

    def _sort_key(item: tuple[str, dict[str, Any]]) -> tuple[int, str]:
        name = item[0]
        try:
            return (TOOL_PREFERRED_ORDER.index(name), name)
        except ValueError:
            return (len(TOOL_PREFERRED_ORDER), name)

    return sorted(tools.items(), key=_sort_key)


def register_tools_with_server(server: Any) -> list[str]:
    """Register all decorated tools with the MCP server."""
    logger.info("Registering %s tools with the MCP server", len(_registered_tools))

    registered_tools: list[str] = []
    server_any = cast(Any, server)

    from ..core.settings_file import get_app_config
    from ..observability.audit import instrument

    app_config = get_app_config()
    from .background import TASK_TOOLS, async_tool, effective_tasks

    tasks_enabled = effective_tasks(app_config.tasks).enabled
    for tool_name, tool_info in iter_tools_in_preferred_order(_registered_tools):
        if not app_config.tool_enabled(tool_name):
            logger.info("Tool '%s' disabled by configuration (tools.*)", tool_name)
            continue
        func = instrument(tool_info["function"], "tool", tool_name)
        annotations = tool_info.get("annotations") or {}
        output_schema = _normalize_output_schema(tool_info.get("output_schema"))
        ui_app = tool_info.get("app")

        @wraps(func)
        def protocol_func(
            *args: Any,
            _bound_func: Callable[..., Any] = func,
            _bound_name: str = tool_name,
            **kwargs: Any,
        ) -> Any:
            return _as_mcp_tool_result(_bound_name, _bound_func(*args, **kwargs))

        tool_kwargs: dict[str, Any] = {
            "name": tool_name,
            "description": tool_info["description"],
        }
        protocol_handler: Callable[..., Any] = protocol_func
        if tasks_enabled and tool_name in TASK_TOOLS:
            protocol_handler = async_tool(protocol_func)
            tool_kwargs["task"] = True
        if annotations:
            tool_kwargs["annotations"] = annotations
        if output_schema is not None:
            tool_kwargs["output_schema"] = output_schema
        if ui_app is not None:
            tool_kwargs["app"] = ui_app
            invoking, invoked = _INVOCATION_LABELS.get(
                tool_name, _DEFAULT_INVOCATION_LABELS
            )
            tool_kwargs["meta"] = {
                # MCP/OpenAI descriptors use these flat keys.
                "openai/toolInvocation/invoking": invoking,
                "openai/toolInvocation/invoked": invoked,
                # Also support the platform checker expecting an object.
                "openai/toolInvocation": {"invoking": invoking, "invoked": invoked},
            }

            # Keep the ChatGPT compatibility alias on model-facing render tools.
            if tool_name in _RENDER_TOOL_NAMES or tool_name == "generate_uml_batch":
                from ..apps.diagram_viewer import DIAGRAM_VIEWER_URI

                tool_kwargs["meta"]["openai/outputTemplate"] = DIAGRAM_VIEWER_URI

        try:
            dec = server_any.tool(**tool_kwargs)
            dec(protocol_handler)
        except TypeError:
            # Compatibility path for older/mock server APIs. The project is pinned to
            # FastMCP 4 in production, but tests intentionally exercise a minimal mock.
            # Drop app= first so mocks that reject unknown kwargs still register tools.
            tool_kwargs.pop("app", None)
            try:
                dec = server_any.tool(**tool_kwargs)
                dec(protocol_handler)
            except TypeError:
                try:
                    dec = server_any.tool(
                        name=tool_name,
                        description=tool_info["description"],
                    )
                    dec(protocol_handler)
                except TypeError:
                    try:
                        dec = server_any.tool(tool_info["description"])
                        dec(protocol_handler)
                    except TypeError:
                        server_any.tool(protocol_handler)

                    if tool_name != protocol_func.__name__:
                        if hasattr(server, "_tools"):
                            tools_map: Any = server._tools
                            tools_map[tool_name] = tools_map.pop(
                                protocol_func.__name__, protocol_func
                            )
                        else:
                            logger.warning(
                                "Could not rename tool '%s' to '%s'; "
                                "server API does not support it",
                                protocol_func.__name__,
                                tool_name,
                            )

        registered_tools.append(tool_name)
        logger.debug("Registered tool: %s", tool_name)

    return registered_tools


def get_tool_registry() -> dict[str, dict[str, Any]]:
    """Get information about all registered tools."""
    return _registered_tools


def get_tool_categories() -> dict[str, list[str]]:
    """Get tools organized by category."""
    categories: dict[str, list[str]] = {}
    for tool_name, tool_info in _registered_tools.items():
        category = tool_info["category"]
        categories.setdefault(category, []).append(tool_name)
    return categories


def clear_tool_registry() -> None:
    """Clear the tool registry (mainly for testing)."""
    _registered_tools.clear()


__all__ = [
    "TOOL_PREFERRED_ORDER",
    "build_display_markdown",
    "clear_tool_registry",
    "get_tool_categories",
    "get_tool_registry",
    "iter_tools_in_preferred_order",
    "mcp_tool",
    "register_tools_with_server",
]
