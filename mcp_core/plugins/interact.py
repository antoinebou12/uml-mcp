"""Shared interactivity for interactive diagram pages (pan/zoom, hide, hover, exports).

Every interactive plugin page inlines the same small helper so readers get one set of
controls everywhere: zoom buttons, Fit and Reset, drag, wheel and pinch, the ``+``
``-`` ``0`` and Esc keys, legend toggles and collapsible groups with a Show all reset,
hover highlights with a tooltip, a Screenshot of the current view, and an Export menu
(SVG, PNG and a self-contained HTML page that reopens with the same state).

Pages stay CSP-locked: put :data:`INTERACT_JS` at the top of the page's one script (see
:func:`with_interact`) and :data:`INTERACT_CSS` in its one stylesheet, so the existing
``sha256`` hashes cover both. The helper reads ``data-ix-*`` attributes on the drawing;
see ``docs/plugins/interactivity.md`` for the markup contract and the JavaScript API.
"""

from __future__ import annotations

import re
from importlib.resources import files

_ASSETS = files(__package__) / "assets"


def _compact(source: str) -> str:
    """Drop block comments, whole-line ``//`` comments and indentation (pages stay small)."""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    lines = (line.strip() for line in source.splitlines())
    return "\n".join(line for line in lines if line and not line.startswith("//"))


INTERACT_JS: str = _compact((_ASSETS / "interact.js").read_text(encoding="utf-8"))
INTERACT_CSS: str = (_ASSETS / "interact.css").read_text(encoding="utf-8")


def with_interact(script: str) -> str:
    """Prefix a page script with the helper; it must run before the page changes the DOM."""
    return INTERACT_JS + "\n" + script


def ix_attrs(**values: str | None) -> str:
    """Render ``data-ix-*`` attributes (escaped, empty values skipped) for SVG/HTML markup.

    ``ix_attrs(node="api", cat="service", label="API")`` gives
    ``' data-ix-node="api" data-ix-cat="service" data-ix-label="API"'``.
    """
    from html import escape

    parts = []
    for key, value in values.items():
        if value is None or value == "":
            continue
        name = "data-ix-" + key.rstrip("_").replace("_", "-")
        parts.append(f' {name}="{escape(str(value), quote=True)}"')
    return "".join(parts)


__all__ = ["INTERACT_CSS", "INTERACT_JS", "ix_attrs", "with_interact"]
