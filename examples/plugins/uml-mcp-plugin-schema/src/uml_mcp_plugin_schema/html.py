"""The interactive page: a CSP-locked standalone HTML file with no network access.

The shared interactivity helper (:mod:`mcp_core.plugins.interact`) gives it the standard
controls: pan, zoom, Fit and Reset, Show (hide join tables or plain tables, collapse groups),
hover highlights with a tooltip, Screenshot and Export (SVG, PNG, interactive HTML), and the
MCP App viewer bridge. The page adds its own: click a table to focus it and its joins and
open its detail card; hover a column to trace its foreign-key path; search tables and
columns; light and dark. Inside the MCP App viewer the page drops its own title (the viewer
has one).
"""

from __future__ import annotations

import base64
import hashlib
import json
from html import escape
from typing import Any

from mcp_core.plugins.interact import INTERACT_CSS, with_interact

from .layout import Layout
from .model import Schema
from .svg import PALETTES, cardinality, css, palette_vars, svg_parts

_PAGE_CSS = (
    "*{box-sizing:border-box}html,body{height:100%;margin:0}"
    "body{display:flex;flex-direction:column;background:var(--bg);color:var(--ink);"
    "font:14px/1.4 Inter,ui-sans-serif,system-ui,-apple-system,'Segoe UI',sans-serif}"
    "header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 14px;"
    "padding:9px 14px;border-bottom:1px solid var(--stroke);background:var(--card)}"
    ".ident{min-width:0}h1{margin:0;font-size:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}"
    ".meta{color:var(--muted);font-size:12px}"
    ".toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:6px}"
    "button,input,summary{font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--stroke);"
    "border-radius:8px;padding:4px 10px;cursor:pointer}"
    "input{cursor:text;width:190px}input::placeholder{color:var(--muted)}"
    "button:hover,summary:hover,input:hover{border-color:var(--accent)}"
    "button:focus-visible,input:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}"
    ".search{position:relative}"
    "#results{position:absolute;z-index:5;top:calc(100% + 4px);left:0;min-width:240px;max-height:260px;overflow:auto;"
    "margin:0;padding:4px;list-style:none;background:var(--card);border:1px solid var(--stroke);border-radius:10px;"
    "box-shadow:0 10px 28px rgba(0,0,0,.22)}#results[hidden]{display:none}"
    "#results button{display:block;width:100%;text-align:left;border:0;background:none;padding:5px 8px}"
    "#results button:hover,#results button.cur{background:var(--head)}"
    "#results .in{color:var(--muted);font-size:12px}"
    "main{flex:1;min-height:0;position:relative;overflow:hidden}"
    "#stage{position:absolute;left:0;top:0;transform-origin:0 0;user-select:none;-webkit-user-select:none}"
    "#stage svg{display:block}.table{cursor:pointer}.col{cursor:default}"
    "#detail{position:absolute;right:12px;top:12px;width:300px;max-height:calc(100% - 24px);overflow:auto;"
    "padding:12px 14px;border:1px solid var(--stroke);border-radius:12px;background:var(--card);"
    "box-shadow:0 12px 32px rgba(0,0,0,.25);cursor:default}#detail[hidden]{display:none}"
    "#detail .kicker{font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent)}"
    "#detail h2{margin:2px 0 4px;font-size:16px;word-break:break-word}"
    "#detail .note{margin:0 0 8px;color:var(--muted);font-size:12.5px}"
    "#detail .close{float:right;padding:0 8px;border:0;font-size:18px;line-height:1.2;background:none}"
    "#detail table{width:100%;border-collapse:collapse;font-size:12.5px;margin:4px 0 8px}"
    "#detail td{padding:3px 4px;border-top:1px solid var(--stroke);vertical-align:top}"
    "#detail td.t{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:11px;color:var(--type)}"
    "#detail .k{color:var(--pk);font-weight:700}#detail .f{color:var(--fk);font-weight:700}"
    "#detail .b{display:inline-block;margin-left:4px;padding:0 5px;border-radius:4px;background:var(--badge);"
    "color:var(--muted);font-size:10px;font-weight:700}"
    "#detail .h{margin:8px 0 2px;font-size:11px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.08em}"
    "#detail .link{display:block;width:100%;text-align:left;border:0;background:none;padding:4px 6px;border-radius:6px;font-size:12.5px}"
    "#detail .link:hover{background:var(--head)}#detail .via{color:var(--muted);font-size:11.5px}"
    ".hint{position:absolute;left:12px;bottom:8px;color:var(--muted);font-size:12px;pointer-events:none}"
    ".sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}"
    "@media (max-width:700px){#detail{left:8px;right:8px;top:auto;bottom:8px;width:auto;max-height:55%}"
    ".hint{display:none}input{width:130px}}"
    # the helper's controls and tooltip in the page palette
    ":root{--ix-ink:var(--ink);--ix-panel:var(--card);--ix-line:var(--stroke);"
    "--ix-accent:var(--accent);--ix-muted:var(--muted)}"
    # inside the MCP App the viewer already shows a title: keep only the toolbar
    ':root[data-embedded="1"] header{padding:5px 8px}'
    ':root[data-embedded="1"] .ident{display:none}'
    ':root[data-embedded="1"] button,:root[data-embedded="1"] input,:root[data-embedded="1"] summary'
    "{padding:3px 8px;font-size:13px}"
)

#: Keeps a traced key path lit while the helper's hover dims everything unrelated.
_TRACE_CSS = (
    ".ix-hovering .rel.on,.ix-hovering .table:has(.col.hl){opacity:1}"
    "#tools .ix-bar{gap:6px}"
)

_SCRIPT = r"""(() => {
  "use strict";
  const root = document.documentElement, main = document.querySelector("main");
  const stage = document.getElementById("stage"), svg = stage.querySelector("svg");
  const data = JSON.parse(document.getElementById("schema-data").textContent);
  const exportCss = JSON.parse(document.getElementById("export-css").textContent);
  const embedded = window.self !== window.top;
  if (embedded) root.dataset.embedded = "1";
  if (root.dataset.auto === "1") root.dataset.theme = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";

  // ---- the model ------------------------------------------------------------------
  const tables = new Map(data.tables.map((t) => [t.name, t]));
  const tableEls = new Map([...svg.querySelectorAll(".table")].map((g) => [g.dataset.table, g]));
  const relEls = [...svg.querySelectorAll(".rel")];
  const groupEls = [...svg.querySelectorAll(".group")];
  const colEl = (table, col) => [...(tableEls.get(table)?.querySelectorAll(".col") || [])].find((c) => c.dataset.col === col);
  const rels = data.relations;
  const lower = (s) => String(s).toLowerCase();
  let selected = null, ix = null;

  const clearMarks = () => svg.querySelectorAll(".dim,.on,.hl").forEach((e) => e.classList.remove("dim", "on", "hl"));
  const detail = document.getElementById("detail");
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };

  // ---- the drawing as a standalone SVG: the export stylesheet, no page-only classes --
  function svgText() {
    const clone = svg.cloneNode(true);
    clone.querySelectorAll(".ix-hidden,.ix-ui").forEach((e) => e.remove());
    clone.querySelectorAll(".dim,.on,.hl,.ix-hover,.ix-rel,.ix-collapsed").forEach((e) => e.classList.remove("dim", "on", "hl", "ix-hover", "ix-rel", "ix-collapsed"));
    const style = document.createElementNS("http://www.w3.org/2000/svg", "style");
    style.textContent = exportCss[root.dataset.theme === "dark" ? "dark" : "light"];
    clone.insertBefore(style, clone.querySelector("defs").nextSibling);
    return new XMLSerializer().serializeToString(clone);
  }

  // ---- the shared controls: pan/zoom, Show, hover, Screenshot, Export, viewer bridge ---
  ix = UmlInteract.create({
    main, stage, content: () => svg, toolbar: document.getElementById("tools"),
    name: data.title || "schema", maxFit: 1.4, minZoom: 0.08, maxZoom: 5, noPan: "#detail",
    catsTitle: "Tables", groupsTitle: "Groups",
    cats: [
      { key: "table", label: "Tables", color: "var(--fk)" },
      { key: "join", label: "Join tables (M:N)", color: "var(--join)" },
    ],
    svgText,
    // the export reopens in the theme on screen, not the reader's system theme
    original: () => UmlInteract.original.replace(/(<html\b[^>]*?)\sdata-auto="1"/, '$1 data-auto="0"'),
    onEscape: () => clear(),
  });

  function center(name) {
    const g = tableEls.get(name);
    if (!g) return;
    const b = g.getBBox(), r = main.getBoundingClientRect();
    const narrow = r.width < 700, room = narrow || detail.hidden ? r.width : r.width - 320;
    const visibleH = narrow && !detail.hidden ? r.height * 0.45 : r.height;
    let k = ix.scale;
    if (k < 0.55) k = Math.min(0.9, Math.max(k, Math.min(room / (b.width + 160), visibleH / (b.height + 120))));
    ix.setView({ k, x: room / 2 - (b.x + b.width / 2) * k, y: visibleH / 2 - (b.y + b.height / 2) * k });
  }

  // a table hidden by Show or a collapsed group comes back when it is searched or jumped to
  function reveal(name) {
    const g = tableEls.get(name);
    if (!g || !g.classList.contains("ix-hidden")) return;
    ix.setCat(g.dataset.ixCat, true);
    String(g.dataset.ixIn || "").split(/\s+/).filter(Boolean).forEach((gid) => ix.setCollapsed(gid, false));
    ix.setHidden(name, false);
  }

  function focus(name, opts = {}) {
    const t = tables.get(name);
    if (!t) return;
    selected = name;
    clearMarks();
    const keep = new Set([name]);
    rels.forEach((r) => { if (r.from === name || r.to === name) { keep.add(r.from); keep.add(r.to); } });
    tableEls.forEach((g, n) => g.classList.toggle("dim", !keep.has(n)));
    tableEls.get(name).classList.add("on");
    relEls.forEach((g, i) => {
      const r = rels[i], mine = r.from === name || r.to === name;
      g.classList.toggle("dim", !mine); g.classList.toggle("on", mine);
    });
    groupEls.forEach((g) => g.classList.toggle("dim", ![...keep].some((n) => (tables.get(n) || {}).group === g.dataset.group)));
    showDetail(t);
    if (opts.column) { const c = colEl(name, opts.column); if (c) c.classList.add("hl"); }
    if (opts.center) center(name);
  }

  function clear() {
    selected = null; clearMarks(); detail.hidden = true;
  }

  function jump(name, column) { reveal(name); focus(name, { center: true, column }); }

  function showDetail(t) {
    const kind = t.join ? "Join table" : t.group ? t.group : "Table";
    const close = el("button", "×", "close"); close.type = "button"; close.setAttribute("aria-label", "Close"); close.addEventListener("click", clear);
    detail.replaceChildren(close, el("div", kind, "kicker"), el("h2", t.name));
    if (t.note) detail.append(el("p", t.note, "note"));
    const tbl = el("table"), body = el("tbody");
    t.columns.forEach((c) => {
      const tr = el("tr"), name = el("td"), type = el("td", c.type, "t");
      if (c.pk) name.append(el("span", "PK ", "k"));
      if (c.fk) name.append(el("span", "FK ", "f"));
      name.append(document.createTextNode(c.name));
      if (c.unique && !c.pk) name.append(el("span", "UQ", "b"));
      if (c.nullable && !c.pk) name.append(el("span", "null", "b"));
      if (c.default) type.append(el("div", "= " + c.default, "via"));
      if (c.note) name.append(el("div", c.note, "via"));
      tr.append(name, type); body.append(tr);
    });
    tbl.append(body); detail.append(tbl);
    const out = rels.filter((r) => r.from === t.name), inc = rels.filter((r) => r.to === t.name && r.from !== t.name);
    const section = (title, list, pick) => {
      if (!list.length) return;
      detail.append(el("div", `${title} · ${list.length}`, "h"));
      list.forEach((r) => {
        const [target, label, via] = pick(r);
        const b = el("button", label, "link"); b.type = "button";
        b.append(el("span", "  " + via, "via"));
        b.addEventListener("click", () => jump(target[0], target[1]));
        detail.append(b);
      });
    };
    section("References", out, (r) => [[r.to, r.tcol], `${r.cols.join(", ")} → ${r.to}.${r.tcol}`, r.card]);
    section("Referenced by", inc, (r) => [[r.from, r.fcol], `${r.from}.${r.cols.join(", ")} → ${r.tcol}`, r.card]);
    detail.hidden = false;
  }

  // ---- hover a column: its foreign-key path -----------------------------------------
  function trace(table, col) {
    const seenCols = new Set(), onRels = new Set(), todo = [[table, col]];
    while (todo.length) {
      const [t, c] = todo.pop(), key = t + "\u0000" + lower(c);
      if (seenCols.has(key)) continue;
      seenCols.add(key);
      rels.forEach((r, i) => {
        if (r.from === t && r.cols.some((n) => lower(n) === lower(c))) { onRels.add(i); todo.push([r.to, r.tcol]); }
        if (r.to === t && lower(r.tcol) === lower(c) && t === table) { onRels.add(i); seenCols.add(r.from + "\u0000" + lower(r.fcol)); }
      });
    }
    if (!onRels.size) return false;
    svg.querySelectorAll(".col.hl").forEach((e) => e.classList.remove("hl"));
    seenCols.forEach((key) => { const [t, c] = key.split("\u0000"); const e = [...(tableEls.get(t)?.querySelectorAll(".col") || [])].find((x) => lower(x.dataset.col) === c); if (e) e.classList.add("hl"); });
    relEls.forEach((g, i) => { g.classList.toggle("on", onRels.has(i)); g.classList.toggle("dim", !onRels.has(i)); });
    return true;
  }
  function untrace() { if (selected) focus(selected); else clearMarks(); }
  svg.addEventListener("pointerover", (e) => {
    if (main.classList.contains("ix-panning")) return;
    const c = e.target.closest && e.target.closest(".col");
    if (!c) return;
    const t = c.closest(".table").dataset.table;
    if (!trace(t, c.dataset.col)) return;
    c.addEventListener("pointerleave", untrace, { once: true });
  });

  // ---- search ---------------------------------------------------------------------
  const input = document.getElementById("q"), results = document.getElementById("results");
  let hits = [], cur = 0;
  const paint = () => [...results.querySelectorAll("button")].forEach((b, i) => b.classList.toggle("cur", i === cur));
  function search() {
    const q = lower(input.value.trim());
    results.replaceChildren(); hits = []; cur = 0;
    if (!q) { results.hidden = true; return; }
    data.tables.forEach((t) => {
      if (lower(t.name).includes(q)) hits.push({ table: t.name, label: t.name, sub: t.group || "table" });
    });
    data.tables.forEach((t) => t.columns.forEach((c) => {
      if (lower(c.name).includes(q)) hits.push({ table: t.name, column: c.name, label: c.name, sub: "in " + t.name });
    }));
    hits = hits.slice(0, 30);
    hits.forEach((h, i) => {
      const li = el("li"), b = el("button", h.label); b.type = "button";
      b.append(el("span", "  " + h.sub, "in"));
      b.addEventListener("click", () => pick(i));
      li.append(b); results.append(li);
    });
    if (!hits.length) results.append(el("li", "No table or column matches", "in"));
    results.hidden = false; paint();
  }
  function pick(i) {
    const h = hits[i];
    if (!h) return;
    results.hidden = true;
    jump(h.table, h.column);
  }
  input.addEventListener("input", search);
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { cur = Math.min(hits.length - 1, cur + 1); paint(); e.preventDefault(); }
    else if (e.key === "ArrowUp") { cur = Math.max(0, cur - 1); paint(); e.preventDefault(); }
    else if (e.key === "Enter") { pick(cur); e.preventDefault(); }
    else if (e.key === "Escape") { input.value = ""; results.hidden = true; }
    e.stopPropagation();
  });
  document.addEventListener("pointerdown", (e) => { if (!e.target.closest(".search")) results.hidden = true; });

  // ---- click a table to focus it (the helper swallows the click that ends a drag) -----
  main.addEventListener("click", (e) => {
    if (e.defaultPrevented || e.composedPath().includes(detail)) return;  // the card may have re-rendered
    const g = e.target.closest && e.target.closest(".table");
    if (g) focus(g.dataset.table); else if (!(e.target.closest && e.target.closest(".ix-ui"))) clear();
  });
  document.addEventListener("keydown", (e) => {
    if (e.target === input || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "/") { input.focus(); e.preventDefault(); }
  });

  // ---- theme ------------------------------------------------------------------------
  const themeBtn = document.getElementById("theme");
  const label = () => { themeBtn.textContent = root.dataset.theme === "dark" ? "Light" : "Dark"; };
  themeBtn.addEventListener("click", () => { root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark"; label(); });
  label();
  window.__schema = { focus, jump, clear, trace, search: (q) => { input.value = q; search(); return hits; },
    get selected() { return selected; }, get zoom() { return ix.scale; }, svgText, htmlText: () => ix.htmlText(), ix };
})();"""


def _hash(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode(
        "ascii"
    )


def json_for_script(data: Any) -> str:
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=True)
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def data_of(schema: Schema) -> dict[str, Any]:
    """What the page needs for the detail card, search and tracing."""

    return {
        "title": schema.title,
        "tables": [
            {
                "name": t.name,
                "group": t.group,
                "note": t.note,
                "join": t.name in schema.join_tables,
                "columns": [
                    {
                        "name": c.name,
                        "type": c.type,
                        "pk": c.pk,
                        "fk": list(c.fk) if c.fk else None,
                        "nullable": c.nullable,
                        "unique": c.unique,
                        "default": c.default,
                        "note": c.note,
                    }
                    for c in t.columns
                ],
            }
            for t in schema.tables
        ],
        "relations": [
            {
                "from": r.source,
                "fcol": r.source_column,
                "cols": list(r.columns),
                "to": r.target,
                "tcol": r.target_column,
                "card": cardinality(r),
                "label": r.label,
            }
            for r in schema.relations
        ],
    }


def page(schema: Schema, lay: Layout) -> str:
    svg, sheet = svg_parts(schema, lay, static=False, theme="light")
    theme_css = (
        f":root,:root[data-theme=light]{{{palette_vars('light')}}}"
        f":root[data-theme=dark]{{{palette_vars('dark')}}}"
    )
    # the helper's rules, then the page's: a traced key path stays lit while a hover dims
    style = _PAGE_CSS + INTERACT_CSS + theme_css + sheet + _TRACE_CSS
    script = with_interact(_SCRIPT)
    export_css = {name: css(PALETTES[name]) for name in PALETTES}
    csp = (
        "default-src 'none'; "
        f"script-src 'sha256-{_hash(script)}'; "
        f"style-src 'sha256-{_hash(style)}'; "
        "img-src data: blob:; base-uri 'none'; form-action 'none'"
    )
    theme = schema.theme if schema.theme in {"light", "dark"} else "light"
    auto = "1" if schema.theme == "auto" else "0"
    n_t, n_r = len(schema.tables), len(schema.relations)
    meta = f"{n_t} tables · {n_r} relationships"
    return (
        "<!doctype html>\n"
        f'<html lang="en" data-theme="{theme}" data-auto="{auto}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta http-equiv="Content-Security-Policy" content="{escape(csp, quote=True)}">'
        f"<title>{escape(schema.title)}</title><style>{style}</style></head><body>"
        f'<header><div class="ident"><h1>{escape(schema.title)}</h1><span class="meta">{meta}</span></div>'
        '<div class="toolbar" role="toolbar" aria-label="Schema controls">'
        '<div class="search"><label class="sr" for="q">Find a table or column</label>'
        '<input id="q" type="search" placeholder="Find table or column  /" autocomplete="off">'
        '<ul id="results" hidden></ul></div>'
        '<button id="theme" type="button">Dark</button>'
        '<div id="tools"></div></div></header>'
        f'<main><div id="stage">{svg}</div>'
        '<aside id="detail" hidden aria-live="polite"></aside>'
        '<div class="hint">Click a table · hover a column to trace its keys · / to search · Esc clears</div></main>'
        f'<script type="application/json" id="schema-data">{json_for_script(data_of(schema))}</script>'
        f'<script type="application/json" id="export-css">{json_for_script(export_css)}</script>'
        # the one script stays the last element of <body>: the HTML export is the page as
        # served plus the reader's state, captured when this script starts
        f"<script>{script}</script></body></html>\n"
    )
