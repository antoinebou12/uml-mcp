"""The editorial page around a drawing: eyebrow, serif title, the SVG, nothing else.

Tokens follow the upstream ``style-guide.md`` defaults. Fonts fall back to local
families because the MCP App sandbox allows no remote stylesheets; a reader with Geist
and Instrument Serif installed sees the upstream look.
"""

from __future__ import annotations

from html import escape

from .svgcheck import Drawing

CSS = """
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
:root {
  --dd-paper: #f5f5f5; --dd-ink: #2d3142; --dd-muted: #4f5d75; --dd-rule: rgba(45,49,66,0.12);
  --dd-sans: 'Geist', 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
  --dd-serif: 'Instrument Serif', 'Iowan Old Style', Georgia, 'Times New Roman', serif;
  --dd-mono: 'Geist Mono', ui-monospace, 'SFMono-Regular', Menlo, Consolas, monospace;
  color-scheme: light;
}
html, body { background: var(--dd-paper); color: var(--dd-ink); }
body { font-family: var(--dd-sans); min-height: 100vh; display: flex; align-items: center;
  justify-content: center; padding: 3rem 2rem; }
.frame { max-width: 1200px; width: 100%; }
.eyebrow { font-family: var(--dd-mono); font-size: 0.66rem; font-weight: 500;
  letter-spacing: 0.18em; text-transform: uppercase; color: var(--dd-muted); margin-bottom: 0.5rem; }
h1 { font-family: var(--dd-serif); font-size: clamp(1.5rem, 2.4vw + 0.75rem, 2rem);
  font-weight: 400; letter-spacing: -0.02em; line-height: 1.15; margin-bottom: 1.5rem; }
.diagram { overflow-x: auto; }
.diagram > svg { display: block; width: 100%; height: auto; min-width: min(900px, 100%); }
@media print { body { padding: 0; } .diagram { overflow: visible; } }
"""


def page(drawing: Drawing, label: str) -> str:
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{escape(drawing.title)}</title>\n"
        f"<style>{CSS}</style>\n</head>\n<body>\n"
        '<main class="frame">\n'
        f'<p class="eyebrow">{escape(label)} · Diagram Design</p>\n'
        f"<h1>{escape(drawing.title)}</h1>\n"
        f'<div class="diagram" tabindex="0" aria-label="{escape(drawing.title)}">\n'
        f"{drawing.svg}\n</div>\n</main>\n</body>\n</html>\n"
    )


def standalone(drawing: Drawing) -> str:
    """The SVG with an explicit size, so rasterisers and image viewers agree."""
    svg = drawing.svg
    head_end = svg.index(">")
    head = svg[:head_end]
    extra = ""
    if " width=" not in head:
        extra += f' width="{drawing.width:g}"'
    if " height=" not in head:
        extra += f' height="{drawing.height:g}"'
    return svg[:head_end] + extra + svg[head_end:]
