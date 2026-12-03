"""Vendor cathrynlavery/diagram-design (MIT) into the bundled diagram-design plugin.

Reads a local checkout of https://github.com/cathrynlavery/diagram-design and writes:

* ``src/uml_mcp_plugin_diagram_design/catalog.json``: one entry per visual type in the
  upstream SKILL.md guide table (label, when to use it, reference file).
* ``src/uml_mcp_plugin_diagram_design/examples/<type>.svg``: the light example of every
  type, as one standalone SVG. The page CSS rules the drawing uses move into an SVG
  ``<style>`` element; the page chrome (eyebrow, heading, Google Fonts link) is dropped
  because the plugin renders its own page.
* ``upstream/references/{type-*,style-guide}.md``, ``upstream/SKILL.md`` and
  ``upstream/LICENSE``: the type guides and house rules that ``scripts/build_plugin_skills.py`` turns into one
  agent skill per type and the ``diagram-design`` guide.

Run from the repo root, then rebuild the skills::

    git clone https://github.com/cathrynlavery/diagram-design /tmp/diagram-design
    uv run python scripts/vendor_diagram_design.py /tmp/diagram-design
    uv run python scripts/build_plugin_skills.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from html.entities import name2codepoint
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "examples" / "plugins" / "uml-mcp-plugin-diagram-design"
PACKAGE = PLUGIN / "src" / "uml_mcp_plugin_diagram_design"
UPSTREAM_URL = "https://github.com/cathrynlavery/diagram-design"

_ROW = re.compile(
    r"^\| (?P<use>.+?) \| \*\*(?P<label>.+?)\*\* \| "
    r"\[type-(?P<key>[a-z0-9-]+)\.md\]\(references/type-[a-z0-9-]+\.md\) \|$",
    re.MULTILINE,
)
#: Page-level selectors; everything else that the SVG uses is kept.
_PAGE_SELECTOR = re.compile(
    r"^(\*|html|body|\.frame|h1|h2|\.eyebrow|\.subtitle|\.lede|\.diagram(-container)?)\b"
    r"|^svg$"
)


def catalog(skill_md: str) -> dict[str, dict[str, str]]:
    found: dict[str, dict[str, str]] = {}
    for match in _ROW.finditer(skill_md):
        key = match["key"]
        found[key] = {
            "label": match["label"],
            "use": match["use"].strip(),
            "reference": f"type-{key}.md",
        }
    return found


def _rules(css: str) -> list[tuple[str, str]]:
    """Top-level CSS rules as (prelude, block) pairs; nested blocks stay whole."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    rules, depth, start, prelude = [], 0, 0, ""
    for index, char in enumerate(css):
        if char == "{":
            if depth == 0:
                prelude, start = css[start:index].strip(), index
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                rules.append((prelude, css[start : index + 1]))
                start = index + 1
    return rules


def _used(selector: str, svg: str) -> bool:
    names = re.findall(r"\.([A-Za-z0-9_-]+)", selector)
    return any(re.search(rf'class="[^"]*\b{re.escape(n)}\b', svg) for n in names)


def svg_css(page_css: str, svg: str) -> str:
    kept = _svg_rules(page_css, svg)
    if not any(
        "var(--" in rule for rule in [svg, *kept] if not rule.startswith(":root")
    ):
        kept = [rule for rule in kept if not rule.startswith(":root")]
    return "\n".join(" ".join(rule.split()) for rule in kept)


_VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,\s*((?:[^()]|\([^()]*\))*))?\)")


def resolve_vars(svg: str, css: str) -> tuple[str, str]:
    """Inline ``:root`` custom properties: resvg and many viewers ignore var()."""
    values: dict[str, str] = {}
    rest = []
    for prelude, block in _rules(css):
        if prelude.startswith(":root"):
            for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;}]+)", block):
                values[name] = value.strip()
        else:
            rest.append(f"{prelude} {block}")

    def substitute(text: str) -> str:
        for _ in range(8):  # properties may reference other properties
            new = _VAR.sub(
                lambda m: values.get(m[1], (m[2] or "").strip() or m[0]), text
            )
            if new == text:
                break
            text = new
        if "var(--" in text:
            raise ValueError(f"unresolved CSS variable in: {text[:80]!r}")
        return text

    return substitute(svg), substitute("\n".join(rest))


def _svg_rules(page_css: str, svg: str) -> list[str]:
    kept = []
    for prelude, block in _rules(page_css):
        if prelude.startswith("@"):
            inner = [
                f"{p} {b}"
                for p, b in _rules(block[1:-1])
                if _used(p, svg) or p.startswith(":root")
            ]
            if inner and not prelude.startswith("@import"):
                kept.append(f"{prelude} {{ {' '.join(inner)} }}")
            continue
        selectors = [s.strip() for s in prelude.split(",")]
        if prelude.startswith(":root") or (
            not all(_PAGE_SELECTOR.match(s) for s in selectors) and _used(prelude, svg)
        ):
            kept.append(f"{prelude} {block}")
    return kept


def _xml_entities(svg: str) -> str:
    """HTML named entities (``&middot;``) as characters; XML knows only five."""

    def replace(match: re.Match[str]) -> str:
        name = match[1]
        if name in {"amp", "lt", "gt", "quot", "apos"} or name not in name2codepoint:
            return match[0]
        return chr(name2codepoint[name])

    svg = re.sub(r"&([A-Za-z][A-Za-z0-9]*);", replace, svg)
    return re.sub(r"<[A-Za-z][^<>]*>", _xml_attributes, svg)


_ATTR = re.compile(r"(\s+)([^\s=/>]+)(\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?")


def _xml_attributes(tag: re.Match[str]) -> str:
    """HTML boolean attributes (``data-exploded``) need ``=""`` in XML."""
    text = tag[0]
    name = re.match(r"<[A-Za-z][^\s/>]*", text)
    assert name
    head, rest = text[: name.end()], text[name.end() :]
    end = re.search(r"\s*/?>$", rest)
    assert end
    attrs = _ATTR.sub(
        lambda m: m[0] if m[3] else f'{m[1]}{m[2]}=""', rest[: end.start()]
    )
    return head + attrs + rest[end.start() :]


_ISLAND = re.compile(
    r'<foreignObject x="(?P<x>[\d.]+)" y="(?P<y>[\d.]+)" width="[\d.]+" '
    r'height="(?P<h>[\d.]+)"><div xmlns="http://www.w3.org/1999/xhtml" '
    r'class="(?P<cls>[\w -]+)"[^>]*>(?P<text>[^<]*)</div></foreignObject>'
)


def _plain_labels(svg: str) -> str:
    """One-line HTML labels as SVG text: they rasterise and pass the validator."""

    def replace(m: re.Match[str]) -> str:
        y = float(m["y"]) + float(m["h"]) / 2
        return (
            f'<text x="{m["x"]}" y="{y:g}" dominant-baseline="central" '
            f'class="{m["cls"]}">{m["text"]}</text>'
        )

    svg = _ISLAND.sub(replace, svg)
    if "<foreignObject" in svg:
        raise ValueError("unconverted foreignObject label")
    return svg


def example_svg(html: str) -> str:
    body = html[html.index("<body") :]
    start = body.index("<svg")
    end = body.rindex("</svg>") + len("</svg>")
    svg = _plain_labels(_xml_entities(body[start:end]))
    if "xmlns=" not in svg[: svg.index(">")]:  # inline HTML SVG may omit it
        svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    css = svg_css(
        "\n".join(re.findall(r"<style[^>]*>(.*?)</style>", html, re.DOTALL)), svg
    )
    svg, css = resolve_vars(svg, css)
    if css:
        # After <title>/<desc> so assistive tech still finds them first.
        anchor = svg.find("</desc>")
        anchor = anchor + len("</desc>") if anchor != -1 else svg.index(">") + 1
        svg = f"{svg[:anchor]}\n  <style><![CDATA[{css}]]></style>{svg[anchor:]}"
    ET.fromstring(svg)  # must stay well-formed XML
    return svg.strip() + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    upstream = Path(argv[0]).resolve()
    skill = upstream / "skills" / "diagram-design"
    types = catalog((skill / "SKILL.md").read_text(encoding="utf-8"))
    references = sorted(p.stem[5:] for p in (skill / "references").glob("type-*.md"))
    missing = set(references) ^ set(types)
    if missing:
        raise SystemExit(f"guide table and references disagree: {sorted(missing)}")
    commit = subprocess.run(
        ["git", "-C", str(upstream), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    examples = PACKAGE / "examples"
    shutil.rmtree(examples, ignore_errors=True)
    examples.mkdir(parents=True)
    for key in types:
        html = (skill / "assets" / f"example-{key}.html").read_text(encoding="utf-8")
        (examples / f"{key}.svg").write_bytes(example_svg(html).encode("utf-8"))

    (PACKAGE / "catalog.json").write_bytes(
        (
            json.dumps(
                {"upstream": UPSTREAM_URL, "commit": commit, "types": types},
                indent=2,
                ensure_ascii=False,
            )
            + "\n"
        ).encode("utf-8")
    )

    refs = PLUGIN / "upstream" / "references"
    shutil.rmtree(refs, ignore_errors=True)
    refs.mkdir(parents=True)
    # Only what the skills are built from; other upstream references are linked at the
    # pinned commit instead of copied.
    used = [
        *(skill / "references").glob("type-*.md"),
        skill / "references" / "style-guide.md",
    ]
    for path in sorted(used):
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        (refs / path.name).write_bytes(text.encode("utf-8"))
    shutil.copyfile(upstream / "LICENSE", PLUGIN / "upstream" / "LICENSE")
    skill_md = (skill / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    (PLUGIN / "upstream" / "SKILL.md").write_bytes(skill_md.encode("utf-8"))
    print(f"OK: {len(types)} types from {UPSTREAM_URL} @ {commit[:7]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
