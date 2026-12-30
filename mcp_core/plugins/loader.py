"""Discover, allow-list and load plugins; route plugin diagram types to renderers."""

from __future__ import annotations

import base64
import importlib.metadata as md
import logging
from dataclasses import asdict, dataclass, field
from typing import Any

from .api import RENDERERS_GROUP, TOOLS_GROUP, PluginContext, Renderer

logger = logging.getLogger(__name__)


@dataclass
class PluginStatus:
    name: str
    group: str  # tools | renderers
    target: str
    distribution: str | None
    version: str | None
    enabled: bool
    loaded: bool = False
    error: str | None = None
    tools: list[str] = field(default_factory=list)
    diagram_types: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


#: Diagram renderers that ship inside the ``uml-mcp`` distribution. With
#: ``plugins.bundled`` (the default) they load without being listed. Only entry points
#: published by ``uml-mcp`` itself qualify, so another package cannot borrow a name,
#: and only renderers: plugin tools add connect-time tokens, so they stay opt-in.
BUNDLED_RENDERERS = frozenset(
    {
        "d3",
        "stack-diagram",
        "archify",
        "llm-visualizer",
        "schema",
        "deps",
        "statechart",
        "trace",
        "c4",
        "timeline",
        "diagram-design",
    }
)
BUNDLED_DISTRIBUTION = "uml-mcp"

#: Loaded renderers by diagram type, and the status of every discovered plugin.
RENDERERS: dict[str, Renderer] = {}
STATUS: list[PluginStatus] = []


def entry_points(group: str) -> list[md.EntryPoint]:
    return list(md.entry_points(group=group))


def discover() -> list[PluginStatus]:
    """Installed plugins (not loaded), for listings and lint."""
    return [status for status, _ep in _discover()]


def _discover() -> list[tuple[PluginStatus, md.EntryPoint]]:
    """Installed plugins with their entry points.

    ``entry_points()`` reads the metadata of every installed package, so it runs once per
    group here rather than once per plugin.
    """
    from ..core.settings_file import get_app_config

    cfg = get_app_config().plugins
    enabled = set(cfg.enabled)
    out = []
    for group, label in ((TOOLS_GROUP, "tools"), (RENDERERS_GROUP, "renderers")):
        for ep in entry_points(group):
            dist = getattr(ep, "dist", None)
            distribution = getattr(dist, "name", None)
            bundled = (
                cfg.bundled
                and label == "renderers"
                and ep.name in BUNDLED_RENDERERS
                and distribution == BUNDLED_DISTRIBUTION
            )
            status = PluginStatus(
                name=ep.name,
                group=label,
                target=ep.value,
                distribution=distribution,
                version=getattr(dist, "version", None),
                enabled=ep.name in enabled or bundled,
            )
            out.append((status, ep))
    return out


def _load_renderer(obj: Any) -> Renderer:
    renderer = obj() if isinstance(obj, type) else obj
    if not isinstance(renderer, Renderer):
        raise TypeError("renderer must define name, diagram_types and render()")
    return renderer


def load_plugins() -> list[PluginStatus]:
    """Load allow-listed plugins; failures are recorded, never raised."""
    from ..core.config import MCP_SETTINGS, DiagramType
    from ..core.settings_file import get_app_config

    catalog = MCP_SETTINGS.diagram_types  # read by tools, resources and validation

    cfg = get_app_config().plugins
    STATUS.clear()
    for status, ep in _discover():
        STATUS.append(status)
        if not status.enabled:
            continue
        try:
            obj = ep.load()
            if status.group == "tools":
                ctx = PluginContext(
                    status.name, dict(cfg.settings.get(status.name) or {})
                )
                obj(ctx)
                status.tools = list(ctx.registered)
            else:
                renderer = _load_renderer(obj)
                configure = getattr(renderer, "configure", None)
                if callable(configure):  # optional: plugins.settings.<name>
                    configure(dict(cfg.settings.get(status.name) or {}))
                for dtype, spec in renderer.diagram_types.items():
                    if dtype in catalog and dtype not in RENDERERS:
                        raise ValueError(f"diagram type {dtype!r} is already built in")
                    RENDERERS[dtype] = renderer
                    catalog[dtype] = DiagramType(
                        backend=f"plugin:{renderer.name}",
                        description=spec.description,
                        formats=list(spec.formats),
                    )
                    status.diagram_types.append(dtype)
            status.loaded = True
            logger.info("Loaded plugin %s (%s)", status.name, status.group)
        except Exception as exc:  # noqa: BLE001 - a broken plugin must not stop the server
            status.error = f"{type(exc).__name__}: {exc}"
            logger.error("Plugin %s failed to load: %s", status.name, status.error)
    missing = set(cfg.enabled) - {s.name for s in STATUS}
    for name in sorted(missing):
        STATUS.append(
            PluginStatus(
                name=name,
                group="?",
                target="",
                distribution=None,
                version=None,
                enabled=True,
                error="not installed",
            )
        )
    return STATUS


def plugin_sample(diagram_type: str, kind: str) -> str | None:
    """A plugin type's own ``example`` or ``template`` (``None`` for built-in types)."""
    renderer = RENDERERS.get(diagram_type)
    spec = renderer.diagram_types.get(diagram_type) if renderer else None
    return getattr(spec, kind, None) if spec else None


def plugin_validate(diagram_type: str, code: str) -> list[str] | None:
    """Problems found by the renderer's optional ``validate`` hook.

    ``None`` means there is nothing to report: a built-in type, a renderer without the
    hook, or a hook that raised (logged, so a bug in a plugin cannot turn a good diagram
    into a validation error).
    """
    renderer = RENDERERS.get(diagram_type)
    check = getattr(renderer, "validate", None)
    if renderer is None or not callable(check):
        return None
    try:
        return [str(message) for message in check(diagram_type, code)]
    except Exception:
        logger.warning(
            "Plugin renderer %s: validate() raised", renderer.name, exc_info=True
        )
        return None


def plugin_warnings(diagram_type: str, code: str) -> list[str]:
    """Problems that still render, from the renderer's optional ``warnings`` hook."""
    renderer = RENDERERS.get(diagram_type)
    check = getattr(renderer, "warnings", None)
    if renderer is None or not callable(check):
        return []
    try:
        return [str(message) for message in check(diagram_type, code)]
    except Exception:
        logger.warning(
            "Plugin renderer %s: warnings() raised", renderer.name, exc_info=True
        )
        return []


def render_with_plugin(
    diagram_type: str, code: str, output_format: str
) -> dict[str, Any]:
    """Render through a plugin renderer; returns the standard result dict."""
    renderer = RENDERERS[diagram_type]
    try:
        out = renderer.render(diagram_type, code, output_format)
    except Exception as exc:  # noqa: BLE001 - surface as a tool error result
        return {
            "code": code,
            "url": None,
            "playground": None,
            "local_path": None,
            "error": f"plugin renderer {renderer.name} failed: {exc}",
        }
    return {
        "code": code,
        "url": out.url,
        "playground": None,
        "local_path": None,
        "source": f"plugin:{renderer.name}",
        "content_base64": base64.b64encode(out.content).decode("ascii"),
        "mime_type": out.mime_type,
    }


__all__ = [
    "RENDERERS",
    "STATUS",
    "PluginStatus",
    "discover",
    "load_plugins",
    "plugin_sample",
    "plugin_validate",
    "render_with_plugin",
]
