"""
Kroki-first diagram rendering pipeline: try Kroki, then optional fallbacks by backend.

Synchronous steps with explicit functions; fallbacks are adapters keyed by backend type.
"""

from __future__ import annotations

import base64
import datetime
import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from tools.kroki.kroki import plantuml_playground_path_segment

from .config import MCP_SETTINGS
from .engine_health import EngineHealth, EngineUnavailable
from .kroki_diagnostics import clean_kroki_error_body
from .mermaid_source import mermaid_theme_from_source, prepare_mermaid_source

logger = logging.getLogger(__name__)

#: Health memory for Kroki's Mermaid engine, the one that hangs on public kroki.io.
MERMAID_ENGINE = EngineHealth(
    "Mermaid",
    cooldown=lambda: float(MCP_SETTINGS.kroki_circuit_cooldown_seconds),
)


# Leave room in the viewer's 30s RPC window for fallback and file delivery.
def _attempt_timeout(force_fetch: bool) -> float:
    limit = float(MCP_SETTINGS.max_render_seconds)
    return min(7.0, limit) if force_fetch else limit


def _http_timeout(force_fetch: bool = False) -> httpx.Timeout:
    if force_fetch:
        return httpx.Timeout(_attempt_timeout(True), connect=2.0, pool=1.0, write=2.0)
    r = float(MCP_SETTINGS.max_render_seconds)
    return httpx.Timeout(connect=3.0, read=r, write=10.0, pool=5.0)


@dataclass(frozen=True)
class DiagramRenderContext:
    """Inputs needed after config resolution and code preparation."""

    diagram_type: str
    backend_type: str
    prepared_code: str
    output_format: str
    output_dir: str | None
    theme: str | None
    scale: float
    # When True, fetch rendered bytes even if MCP_URL_ONLY is set (inline image tools).
    force_fetch: bool = False


def _url_only_mode(ctx: DiagramRenderContext) -> bool:
    """Whether this render should skip image byte downloads."""
    if ctx.force_fetch:
        return False
    return bool(MCP_SETTINGS.url_only)


# Backends whose public Kroki renderer fails often enough (kroki.io's Mermaid returns 500
# or hangs while the service itself is up) that the URL-only link is checked before it is
# returned. Add a backend here to extend the check.
_VERIFIED_URL_BACKENDS = frozenset({"mermaid"})


def _verify_kroki_link(url: str, timeout: float | None) -> None:
    """Raise unless ``url`` currently renders.

    URL-only mode otherwise returns the Kroki link without ever contacting Kroki, so a
    dead link was reported as a success and the mermaid.ink fallback could never run.
    The body is discarded: only the status matters.
    """
    from tools.kroki.kroki import KrokiHTTPError

    response = httpx.get(url, timeout=timeout, follow_redirects=True)
    if response.status_code >= 400:
        raise KrokiHTTPError(response, response.content)


def _prepare_plantuml_family(code: str, theme: str | None) -> str:
    """Wrap ``@startuml`` / ``@enduml`` and inject ``!theme`` when missing."""
    aliases = {"light": "plain", "white": "plain", "dark": "cyborg", "black": "cyborg"}
    theme = aliases.get(theme or "", theme)
    prepared = re.sub(
        r"(?m)^(\s*!theme\s+)(light|white|dark|black)\b",
        lambda m: m[1] + aliases[m[2]],
        code.strip(),
    )
    if "@startuml" not in prepared:
        prepared = f"@startuml\n{prepared}"
    if "@enduml" not in prepared:
        prepared = f"{prepared}\n@enduml"
    if theme and "!theme" not in prepared:
        prepared = re.sub(
            r"(?m)^([ \t]*@startuml[^\r\n]*)",
            lambda match: match[1] + f"\n!theme {theme}",
            prepared,
            count=1,
        )
    return prepared


def _prepare_d2_theme(code: str, theme: str | None) -> str:
    """Prefix D2 ``vars.d2-config.theme-id`` when the source has no theme yet."""
    from mcp_core.core.diagram_themes import resolve_d2_theme_id

    prepared = code.strip()
    theme_id = resolve_d2_theme_id(theme)
    if theme_id is None or "d2-config" in prepared or "theme-id" in prepared:
        return prepared
    return f"vars: {{\n  d2-config: {{\n    theme-id: {theme_id}\n  }}\n}}\n{prepared}"


PLUGIN_THEMES = ("light", "dark", "auto")


def _prepare_plugin_theme(code: str, theme: str | None) -> str:
    """Apply ``light``/``dark``/``auto`` to a plugin source that is a JSON object.

    Plugin sources keep their theme in a top-level ``theme`` field, so the viewer's theme
    picker and the ``theme`` argument work for every plugin without each one parsing it.
    Anything that is not a JSON object, or any other theme name, is left untouched.
    """
    choice = (theme or "").strip().lower()
    if choice not in PLUGIN_THEMES:
        return code
    try:
        data = json.loads(code)
    except ValueError:
        return code
    if not isinstance(data, dict):
        return code
    data["theme"] = choice
    return json.dumps(data, indent=2)


def prepare_diagram_code(code: str, backend_type: str, theme: str | None) -> str:
    """Strip and wrap PlantUML when needed; TikZ snippets get standalone wrap; Mermaid gets
    fence/escape cleanup and an optional theme; else strip only."""
    prepared_code = code.strip()
    if backend_type == "mermaid":
        prepared_code = prepare_mermaid_source(prepared_code, theme)
    elif backend_type in ("plantuml", "c4plantuml"):
        prepared_code = _prepare_plantuml_family(prepared_code, theme)
    elif backend_type == "d2":
        prepared_code = _prepare_d2_theme(prepared_code, theme)
    elif backend_type.startswith("plugin:"):
        prepared_code = _prepare_plugin_theme(prepared_code, theme)
    elif backend_type == "tikz" and "\\documentclass" not in prepared_code:
        from tools.kroki.tikz import wrap_tikz_standalone

        prepared_code = wrap_tikz_standalone(prepared_code)
    return prepared_code


def _mime_for_output_format(output_format: str) -> str | None:
    """Normalized MIME type for the requested output format (image/text)."""
    fmt = (output_format or "").lower().strip()
    mapping = {
        "svg": "image/svg+xml",
        "png": "image/png",
        "pdf": "application/pdf",
        "jpeg": "image/jpeg",
        "txt": "text/plain; charset=utf-8",
        "html": "text/html; charset=utf-8",
        "base64": None,
    }
    return mapping.get(fmt)


def _save_plugin_output(ctx: DiagramRenderContext, out: dict[str, Any]) -> None:
    """Write a plugin result under ``output_dir`` and report it as ``local_path``.

    Mirrors the Kroki path: when the file is written the bytes are not repeated in
    ``content_base64`` (an interactive HTML page can be large), and when it cannot be
    written the content is returned instead.
    """
    if not ctx.output_dir or not out.get("content_base64"):
        return
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d%H%M%S")
    path = Path(ctx.output_dir) / f"{ctx.diagram_type}_{stamp}.{ctx.output_format}"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(out["content_base64"]))
    except OSError as exc:
        logger.warning(
            "Could not save diagram to %s (%s); returning the content only.", path, exc
        )
        return
    out["local_path"] = str(path)
    del out["content_base64"]
    logger.info("Diagram saved to %s", path)


def _attach_render_metadata(
    out: dict[str, Any],
    *,
    attempts: list[dict[str, Any]],
    fallback_used: bool,
    render_ms: float,
    cache_hit: bool,
    output_format: str,
) -> dict[str, Any]:
    out["attempts"] = attempts
    out["fallback_used"] = fallback_used
    out["render_ms"] = round(render_ms, 2)
    out["cache_hit"] = cache_hit
    mime = _mime_for_output_format(output_format)
    if mime is not None:
        out["mime_type"] = mime
    return out


def _engine_alive(exc: Exception) -> bool | None:
    """What a failed Kroki call says about the engine: True = it answered (the diagram
    was the problem), False = it is down or hanging, None = nothing either way."""
    from tools.kroki.kroki import KrokiConnectionError, KrokiHTTPError

    if isinstance(exc, KrokiHTTPError):
        status = getattr(exc.response, "status_code", None)
        if isinstance(status, int):
            if status >= 500 or status == 429:
                return False
            if status in (400, 413, 422):
                return True
        return None
    # httpx errors come from the URL-only link check; Kroki* errors from the client.
    if isinstance(exc, (KrokiConnectionError, httpx.TransportError, TimeoutError)):
        return False
    return None


def _breaker_applies(ctx: DiagramRenderContext) -> bool:
    """Route around the Mermaid engine only when there is a fallback to route to."""
    return ctx.backend_type == "mermaid" and bool(MCP_SETTINGS.diagram_fallback_enabled)


def _handle_diagram_error(e: Exception, code: str) -> str:
    """Return actionable error message for diagram generation failures."""
    if isinstance(e, EngineUnavailable):
        return (
            f"Kroki's {e.engine} renderer has been failing, so it is being skipped for "
            f"another {e.retry_in:.0f}s (set MCP_KROKI_CIRCUIT_COOLDOWN_SECONDS=0 to "
            "always try it)."
        )
    try:
        from tools.kroki.kroki import KrokiConnectionError, KrokiHTTPError
    except ImportError:
        return f"Unexpected error generating diagram: {type(e).__name__}: {e!s}"

    if isinstance(e, KrokiHTTPError):
        status = getattr(e.response, "status_code", None)
        # Kroki's body is the renderer's own diagnosis (line number, what was
        # expected); keep it so the caller can repair the diagram.
        detail = clean_kroki_error_body(e.content).rstrip(".")
        if status == 404:
            return (
                "Diagram service endpoint not found. Check KROKI_SERVER and that "
                "the service is running."
            )
        if status == 503:
            return (
                "Diagram service temporarily unavailable. Check KROKI_SERVER and "
                "network connectivity."
            )
        if status == 400:
            if detail:
                return (
                    f"Diagram syntax error: {detail}. Fix the diagram source and "
                    "retry (examples: uml://examples)."
                )
            return (
                "Diagram code syntax error. Check examples at uml://examples resource "
                "for valid syntax."
            )
        suffix = f": {detail}" if detail else ""
        return f"Diagram service returned HTTP {status}{suffix}. Check KROKI_SERVER and network."
    if isinstance(e, KrokiConnectionError):
        detail = str(e).lower()
        if "timeout" in detail or "timed out" in detail:
            return (
                "Diagram service timed out (retryable). Retry the request; Mermaid "
                "diagrams fail fast from Kroki then try mermaid.ink when fallback is enabled."
            )
        return (
            "Cannot connect to diagram service (retryable). Check KROKI_SERVER and "
            "network connectivity."
        )
    if isinstance(e, (httpx.TimeoutException, TimeoutError)):
        return (
            "Diagram service timed out (retryable). Retry the request; Mermaid "
            "diagrams fail fast from Kroki then try mermaid.ink when fallback is enabled."
        )
    return f"Unexpected error generating diagram: {type(e).__name__}: {e!s}"


def _plantuml_playground_for(code: str) -> tuple[str, str]:
    """Return (encoded payload, public playground URL) for PlantUML source."""
    from tools.kroki.plantuml import PlantUML

    encoded = PlantUML(url="https://www.plantuml.com/plantuml").deflate_and_encode(code)
    playground = (
        "https://www.plantuml.com/plantuml/uml/"
        f"{plantuml_playground_path_segment(encoded)}"
    )
    return encoded, playground


def _save_plantuml_bytes(
    content: bytes,
    *,
    diagram_type: str,
    output_format: str,
    output_dir: str | None,
    label: str,
) -> str | None:
    if not output_dir:
        return None
    filename_prefix = (
        f"{diagram_type}_{datetime.datetime.now(datetime.UTC).strftime('%Y%m%d%H%M%S')}"
    )
    out_dir = Path(output_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{filename_prefix}.{output_format}"
        path.write_bytes(content)
        logger.info("Diagram saved to %s via %s", path, label)
        return str(path)
    except OSError as e:
        logger.warning("Could not save diagram to %s (%s)", out_dir, e)
        return None


def _maybe_scale_svg(content: bytes, output_format: str, scale: float) -> bytes:
    if (
        output_format.lower() == "svg"
        and scale is not None
        and abs(scale - 1.0) >= 1e-9
        and scale >= 0.1
    ):
        from tools.kroki.kroki import scale_svg

        return scale_svg(content, scale)
    return content


def _generate_diagram_plantuml_jar(
    diagram_type: str,
    code: str,
    output_format: str,
    output_dir: str | None,
    scale: float,
    *,
    force_fetch: bool = False,
) -> dict[str, Any]:
    """Render with a local ``plantuml.jar`` (offline / privacy-friendly)."""
    from tools.kroki.plantuml_jar import JAR_OUTPUT_FORMATS, render_plantuml_jar

    fmt = output_format.lower()
    if fmt not in JAR_OUTPUT_FORMATS:
        raise ValueError(f"PlantUML JAR does not support format '{output_format}'")

    logger.info("Using local PlantUML JAR fallback for %s", diagram_type)
    content = render_plantuml_jar(
        code,
        fmt,
        jar_path=MCP_SETTINGS.plantuml_jar_path or None,
        java_path=MCP_SETTINGS.java_path or None,
        timeout=_attempt_timeout(force_fetch),
    )
    content = _maybe_scale_svg(content, fmt, scale)
    encoded, playground = _plantuml_playground_for(code)
    local_path = _save_plantuml_bytes(
        content,
        diagram_type=diagram_type,
        output_format=fmt,
        output_dir=output_dir,
        label="PlantUML JAR",
    )
    out: dict[str, Any] = {
        "code": code,
        "url": playground,
        "playground": playground,
        "local_path": local_path,
        "source": "plantuml_jar",
        "encoded": encoded,
    }
    if local_path is None and content:
        out["content_base64"] = base64.b64encode(content).decode("ascii")
    return out


def _generate_diagram_plantuml_fallback(
    diagram_type: str,
    code: str,
    output_format: str,
    output_dir: str | None,
    scale: float,
    *,
    force_fetch: bool = False,
) -> dict[str, Any]:
    """Fallback when Kroki fails: prefer local JAR, then PlantUML HTTP server."""
    from tools.kroki.plantuml import PlantUML
    from tools.kroki.plantuml_jar import jar_available

    if jar_available(
        jar_path=MCP_SETTINGS.plantuml_jar_path or None,
        java_path=MCP_SETTINGS.java_path or None,
    ):
        try:
            return _generate_diagram_plantuml_jar(
                diagram_type,
                code,
                output_format,
                output_dir,
                scale,
                force_fetch=force_fetch,
            )
        except Exception as jar_error:  # noqa: BLE001 - fall through to HTTP server
            logger.warning(
                "PlantUML JAR fallback failed for %s: %s; trying PlantUML server",
                diagram_type,
                jar_error,
            )

    plantuml_server = MCP_SETTINGS.plantuml_server
    logger.info("Using PlantUML server fallback: %s", plantuml_server)

    plantuml_client = PlantUML(url=plantuml_server)
    encoded = plantuml_client.deflate_and_encode(code)
    url = f"{plantuml_server}/{output_format}/{encoded}"
    playground = (
        "https://www.plantuml.com/plantuml/uml/"
        f"{plantuml_playground_path_segment(encoded)}"
    )

    if MCP_SETTINGS.url_only and not force_fetch:
        return {
            "code": code,
            "url": url,
            "playground": playground,
            "local_path": None,
            "source": "plantuml_server",
        }

    response = httpx.get(url, timeout=_http_timeout(force_fetch))
    response.raise_for_status()
    content = _maybe_scale_svg(response.content, output_format, scale)

    local_path = _save_plantuml_bytes(
        content,
        diagram_type=diagram_type,
        output_format=output_format,
        output_dir=output_dir,
        label="PlantUML fallback",
    )

    out = {
        "code": code,
        "url": url,
        "playground": playground,
        "local_path": local_path,
        "source": "plantuml_server",
    }
    if local_path is None and content:
        out["content_base64"] = base64.b64encode(content).decode("ascii")
    return out


def _generate_diagram_mermaid_fallback(
    diagram_type: str,
    code: str,
    output_format: str,
    output_dir: str | None,
    *,
    force_fetch: bool = False,
) -> dict[str, Any]:
    """Fallback to Mermaid.ink when Kroki fails."""
    from tools.kroki.mermaid import generate_mermaid_urls

    mermaid_ink_server = MCP_SETTINGS.mermaid_ink_server
    logger.info("Using Mermaid.ink fallback: %s", mermaid_ink_server)

    urls = generate_mermaid_urls(
        diagram_text=code,
        theme=mermaid_theme_from_source(code),
        image_format=output_format.lower(),
        ink_base=mermaid_ink_server,
    )
    url = urls.image_url
    playground = urls.edit_url

    if MCP_SETTINGS.url_only and not force_fetch:
        return {
            "code": code,
            "url": url,
            "playground": playground,
            "local_path": None,
            "source": "mermaid_ink",
        }

    response = httpx.get(url, timeout=_http_timeout(force_fetch))
    response.raise_for_status()
    content = response.content

    local_path = None
    if output_dir:
        filename_prefix = f"{diagram_type}_{datetime.datetime.now(datetime.UTC).strftime('%Y%m%d%H%M%S')}"
        out_dir = Path(output_dir)
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / f"{filename_prefix}.{output_format}"
            path.write_bytes(content)
            local_path = str(path)
            logger.info("Diagram saved to %s via Mermaid.ink fallback", local_path)
        except OSError as e:
            logger.warning("Could not save diagram to %s (%s)", out_dir, e)
            local_path = None

    out: dict[str, Any] = {
        "code": code,
        "url": url,
        "playground": playground,
        "local_path": local_path,
        "source": "mermaid_ink",
    }
    if local_path is None and content:
        out["content_base64"] = base64.b64encode(content).decode("ascii")
    return out


def try_kroki_render(
    ctx: DiagramRenderContext,
    kroki_client: Any = None,
) -> tuple[dict[str, Any] | None, Exception | None]:
    """
    Attempt Kroki render. Returns (result_dict, None) on success or (None, exception).
    """
    from mcp_core.core.utils import get_kroki_client

    client = kroki_client if kroki_client is not None else get_kroki_client()
    filename_prefix = f"{ctx.diagram_type}_{datetime.datetime.now(datetime.UTC).strftime('%Y%m%d%H%M%S')}"

    # Mermaid often times out on public Kroki; fail fast so mermaid.ink can run.
    kroki_timeout: float | None = _attempt_timeout(True) if ctx.force_fetch else None
    if ctx.backend_type == "mermaid":
        kroki_timeout = min(
            float(MCP_SETTINGS.kroki_mermaid_timeout_seconds),
            _attempt_timeout(ctx.force_fetch),
        )

    breaker_on = _breaker_applies(ctx)
    if breaker_on and MERMAID_ENGINE.is_open():
        logger.info(
            "Skipping Kroki for %s: Mermaid engine is failing", ctx.diagram_type
        )
        return None, EngineUnavailable(MERMAID_ENGINE.name, MERMAID_ENGINE.retry_in())

    try:
        logger.info("Attempting Kroki for %s diagram", ctx.diagram_type)
        if _url_only_mode(ctx):
            kroki_url = client.get_url(
                ctx.backend_type, ctx.prepared_code, ctx.output_format
            )
            # Only worth checking when a failure can fall back to something else.
            verified = (
                ctx.backend_type in _VERIFIED_URL_BACKENDS
                and MCP_SETTINGS.diagram_fallback_enabled
            )
            if verified:
                _verify_kroki_link(kroki_url, kroki_timeout)
                if breaker_on:
                    MERMAID_ENGINE.success()
            playground = client.get_playground_url(ctx.backend_type, ctx.prepared_code)
            out_url_only: dict[str, Any] = {
                "code": ctx.prepared_code,
                "url": kroki_url,
                "playground": playground,
                "local_path": None,
                "source": "kroki",
            }
            logger.info(
                "URL-only Kroki for %s diagram (no image fetch%s)",
                ctx.diagram_type,
                ", link verified" if verified else "",
            )
            return out_url_only, None

        result = client.generate_diagram(
            ctx.backend_type,
            ctx.prepared_code,
            ctx.output_format,
            timeout=kroki_timeout,
        )
        if breaker_on:
            MERMAID_ENGINE.success()
        content = result["content"]
        if (
            ctx.output_format.lower() == "svg"
            and ctx.scale is not None
            and abs(ctx.scale - 1.0) >= 1e-9
            and ctx.scale >= 0.1
        ):
            from tools.kroki.kroki import scale_svg

            content = scale_svg(content, ctx.scale)

        local_path = None
        if ctx.output_dir:
            out_dir = Path(ctx.output_dir)
            path = out_dir / f"{filename_prefix}.{ctx.output_format}"
            try:
                out_dir.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
                local_path = str(path)
                logger.info("Diagram saved to %s", local_path)
            except OSError as e:
                logger.warning(
                    "Could not save diagram to %s (%s); returning Kroki URL only.",
                    path,
                    e,
                )
                local_path = None

        out: dict[str, Any] = {
            "code": ctx.prepared_code,
            "url": result["url"],
            "playground": result.get("playground"),
            "local_path": local_path,
            "source": "kroki",
        }
        if local_path is None and content:
            out["content_base64"] = base64.b64encode(content).decode("ascii")

        logger.info("Successfully generated %s diagram via Kroki", ctx.diagram_type)
        return out, None
    except Exception as e:  # noqa: BLE001 - forward any render failure to the fallback pipeline
        logger.warning(
            "Kroki failed for %s: %s. Attempting fallback...",
            ctx.diagram_type,
            str(e),
        )
        if breaker_on:
            alive = _engine_alive(e)
            if alive is False:
                MERMAID_ENGINE.failure()
            elif alive is True:
                MERMAID_ENGINE.success()
        return None, e


def run_fallback_if_needed(
    ctx: DiagramRenderContext,
    kroki_error: Exception,
) -> dict[str, Any]:
    """
    Run backend-specific fallback after Kroki failure, or return aggregated error dict.

    On error, the returned dict includes ``attempts`` and ``fallback_used``.
    On success, returns the same shape as Kroki (no ``attempts``; added by pipeline).
    """
    kroki_summary = _handle_diagram_error(kroki_error, ctx.prepared_code)
    kroki_attempt: dict[str, Any] = {
        "backend": "kroki",
        "ok": False,
        "error_summary": kroki_summary,
    }

    if ctx.backend_type == "plantuml":
        try:
            logger.info("Falling back to PlantUML for %s", ctx.diagram_type)
            result = _generate_diagram_plantuml_fallback(
                ctx.diagram_type,
                ctx.prepared_code,
                ctx.output_format,
                ctx.output_dir,
                ctx.scale,
                force_fetch=ctx.force_fetch,
            )
            return result
        except Exception as fallback_error:  # noqa: BLE001 - aggregate any fallback failure into the error dict
            logger.error(
                "Fallback also failed for %s: %s", ctx.diagram_type, str(fallback_error)
            )
            error_msg = (
                f"Primary (Kroki) failed: {kroki_summary}. "
                f"Fallback also failed: {fallback_error!s}"
            )
            return {
                "code": ctx.prepared_code,
                "url": None,
                "playground": None,
                "local_path": None,
                "error": error_msg,
                "attempts": [
                    kroki_attempt,
                    {
                        "backend": "plantuml",
                        "ok": False,
                        "error_summary": str(fallback_error),
                    },
                ],
                "fallback_used": True,
            }

    if ctx.backend_type == "mermaid":
        try:
            logger.info("Falling back to Mermaid.ink for %s", ctx.diagram_type)
            return _generate_diagram_mermaid_fallback(
                ctx.diagram_type,
                ctx.prepared_code,
                ctx.output_format,
                ctx.output_dir,
                force_fetch=ctx.force_fetch,
            )
        except Exception as fallback_error:  # noqa: BLE001 - aggregate any fallback failure into the error dict
            logger.error(
                "Fallback also failed for %s: %s", ctx.diagram_type, str(fallback_error)
            )
            error_msg = (
                f"Primary (Kroki) failed: {kroki_summary}. "
                f"Fallback also failed: {fallback_error!s}"
            )
            return {
                "code": ctx.prepared_code,
                "url": None,
                "playground": None,
                "local_path": None,
                "error": error_msg,
                "attempts": [
                    kroki_attempt,
                    {
                        "backend": "mermaid_ink",
                        "ok": False,
                        "error_summary": str(fallback_error),
                    },
                ],
                "fallback_used": True,
            }

    logger.error("No fallback available for %s backend", ctx.backend_type)
    error_msg = (
        f"Primary (Kroki) failed: {kroki_summary}. "
        f"No fallback available for backend '{ctx.backend_type}'."
    )
    return {
        "code": ctx.prepared_code,
        "url": None,
        "playground": None,
        "local_path": None,
        "error": error_msg,
        "attempts": [
            kroki_attempt,
            {
                "backend": "none",
                "ok": False,
                "error_summary": f"No fallback for backend '{ctx.backend_type}'",
            },
        ],
        "fallback_used": False,
    }


def _kroki_failure_when_fallback_disabled(
    ctx: DiagramRenderContext,
    kroki_error: Exception,
) -> dict[str, Any]:
    """Error shape when Kroki failed and PlantUML/Mermaid fallback is turned off."""
    kroki_summary = _handle_diagram_error(kroki_error, ctx.prepared_code)
    kroki_attempt: dict[str, Any] = {
        "backend": "kroki",
        "ok": False,
        "error_summary": kroki_summary,
    }
    error_msg = (
        f"Primary (Kroki) failed: {kroki_summary}. "
        "Diagram fallback is disabled (see MCP_DIAGRAM_FALLBACK, VERCEL, USE_LOCAL_KROKI)."
    )
    return {
        "code": ctx.prepared_code,
        "url": None,
        "playground": None,
        "local_path": None,
        "error": error_msg,
        "attempts": [
            kroki_attempt,
            {
                "backend": "none",
                "ok": False,
                "error_summary": "Diagram fallback disabled",
            },
        ],
        "fallback_used": False,
    }


def run_diagram_pipeline(
    ctx: DiagramRenderContext,
    kroki_client: Any = None,
) -> dict[str, Any]:
    """Plugin renderer (for plugin diagram types), else Kroki then optional fallbacks."""
    t0 = time.perf_counter()

    def elapsed_ms() -> float:
        return (time.perf_counter() - t0) * 1000

    if ctx.backend_type.startswith("plugin:"):
        from ..plugins.loader import render_with_plugin

        out = render_with_plugin(ctx.diagram_type, ctx.prepared_code, ctx.output_format)
        if not out.get("error"):
            _save_plugin_output(ctx, out)
            _attach_render_metadata(
                out,
                attempts=[{"backend": out["source"], "ok": True}],
                fallback_used=False,
                render_ms=elapsed_ms(),
                cache_hit=False,
                output_format=ctx.output_format,
            )
        return out

    success, err = try_kroki_render(ctx, kroki_client=kroki_client)
    if success is not None:
        out = dict(success)
        _attach_render_metadata(
            out,
            attempts=[{"backend": "kroki", "ok": True}],
            fallback_used=False,
            render_ms=elapsed_ms(),
            cache_hit=False,
            output_format=ctx.output_format,
        )
        return out

    assert err is not None
    kroki_attempt: dict[str, Any] = {
        "backend": "kroki",
        "ok": False,
        "error_summary": _handle_diagram_error(err, ctx.prepared_code),
    }
    if not MCP_SETTINGS.diagram_fallback_enabled:
        result = _kroki_failure_when_fallback_disabled(ctx, err)
    else:
        result = run_fallback_if_needed(ctx, err)

    if result.get("error"):
        out = dict(result)
        out["render_ms"] = round(elapsed_ms(), 2)
        out["cache_hit"] = False
        mime = _mime_for_output_format(ctx.output_format)
        if mime is not None:
            out["mime_type"] = mime
        return out

    out = dict(result)
    _attach_render_metadata(
        out,
        attempts=[
            kroki_attempt,
            {"backend": out["source"], "ok": True},
        ],
        fallback_used=True,
        render_ms=elapsed_ms(),
        cache_hit=False,
        output_format=ctx.output_format,
    )
    return out
