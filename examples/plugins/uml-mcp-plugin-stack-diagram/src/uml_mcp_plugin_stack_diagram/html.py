"""Standalone, CSP-locked HTML page: shared pan/zoom/hide/export controls, themes, presets,
focus and path tracing."""

from __future__ import annotations

import base64
import hashlib
import json
from html import escape
from typing import Any

from mcp_core.plugins.interact import INTERACT_CSS, with_interact

from .layout import Layout
from .render import (
    Skin,
    group_trail,
    legend_counts,
    resolve_theme,
    style_name,
    svg_parts,
    vars_css,
)
from .spec import Spec

_PAGE_CSS = (
    "*{box-sizing:border-box}html,body{height:100%;margin:0}"
    "body{display:flex;flex-direction:column;background:var(--bg);color:var(--ink);"
    "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif}"
    "header{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px 16px;"
    "padding:10px 16px;border-bottom:1px solid var(--edge);background:var(--panel)}"
    "h1{margin:0;font-size:16px}.meta{color:var(--muted);font-size:12px}"
    ".toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:6px}"
    "button,select{font:inherit;color:var(--ink);background:var(--bg);border:1px solid var(--edge);"
    "border-radius:8px;padding:4px 9px;font-size:13px;cursor:pointer}"
    "button:hover,select:hover{border-color:var(--accent)}"
    "button:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}"
    ".toolbar>button[aria-pressed=true]{border-color:var(--accent);color:var(--accent)}"
    "main{flex:1;min-height:0;position:relative;overflow:hidden}"
    # clicking or dragging nodes must not select their text; the detail panel stays selectable
    "#stage{user-select:none;-webkit-user-select:none}"
    "#stage{position:absolute;left:0;top:0;transform-origin:0 0}#stage svg{display:block}"
    ".node,.gwrap{transition:opacity .15s}.edge{transition:opacity .15s}.node{cursor:pointer}"
    # a wide invisible line under each edge, so hovering an edge is easy
    ".hit{fill:none;stroke:transparent;stroke-width:12}"
    ".ix-collapsed .box,.ix-collapsed .gbox{stroke-dasharray:5 4}"
    ".legend-entry{cursor:pointer}"
    ".node.sel .card,.node.sel .tile{stroke-width:2.6}"
    ".node.sel{filter:drop-shadow(0 0 7px var(--accent))}"
    # a traced path: its nodes and edges take the accent colour, everything else dims
    ".node.on .card,.node.on .tile{stroke:var(--accent);stroke-width:2.4}"
    ".edge.on .line{stroke:var(--accent);stroke-width:2.8}"
    # the panel docks on the right; the diagram re-fits into the space left of it
    "#passport{position:absolute;right:14px;top:14px;z-index:45;width:272px;max-height:calc(100% - 28px);overflow:auto;"
    "padding:14px;border:1px solid var(--edge);border-radius:12px;background:var(--panel);"
    "box-shadow:0 10px 30px rgba(0,0,0,.25);cursor:default}"
    "#passport[hidden]{display:none}"
    "#passport h2{margin:2px 0 4px;font-size:15px}#passport .kicker{font-size:10px;letter-spacing:.14em;"
    "color:var(--accent);text-transform:uppercase}"
    "#passport .sub{color:var(--muted);font-size:12px;margin:0 0 8px}"
    "#passport .reach{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:8px 0}"
    "#passport .reach div{border:1px solid var(--edge);border-radius:8px;padding:6px 8px;font-size:12px;color:var(--muted)}"
    "#passport .reach b{display:block;color:var(--ink);font-size:16px}"
    "#passport ul{list-style:none;margin:4px 0 8px;padding:0}"
    "#passport li button{width:100%;text-align:left;border:0;padding:4px 6px;background:none;border-radius:6px}"
    "#passport li button:hover{background:var(--bg)}"
    "#passport .close{float:right;padding:0 8px}"
    "#passport .chips{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 8px}"
    ".chip{display:inline-block;padding:1px 8px;border:1px solid var(--edge);border-radius:999px;"
    "background:var(--bg);font-size:12px;color:var(--ink)}"
    "#passport ol.steps{list-style:none;margin:6px 0 0;padding:0;display:grid;gap:6px}"
    "#passport ol.steps li{display:flex;align-items:center;gap:6px;flex-wrap:wrap}"
    "#passport ol.steps .n{width:18px;height:18px;border-radius:50%;background:var(--accent);"
    "color:var(--bg);font-size:11px;font-weight:700;display:inline-grid;place-items:center}"
    "#passport .via{color:var(--muted);font-size:12px}"
    ".hint{position:absolute;right:14px;bottom:10px;color:var(--muted);font-size:12px;pointer-events:none}"
    ".live .line{stroke-dasharray:7 7;animation:flow 1.1s linear infinite}"
    "@keyframes flow{to{stroke-dashoffset:-14}}"
    "@media (prefers-reduced-motion:reduce){.live .line{animation:none}}"
    "@media (max-width:640px){#passport{width:calc(100% - 28px)}.hint{display:none}}"
    # inside the MCP App the viewer already has a header: keep only a slim title and toolbar
    ':root[data-embedded="1"] header{padding:6px 10px}'
    ':root[data-embedded="1"] h1{font-size:14px}'
    ':root[data-embedded="1"] .meta{display:none}'
    ':root[data-embedded="1"] button,:root[data-embedded="1"] select{padding:3px 9px;font-size:13px}'
)

# The page's own behaviour. Pan, zoom, fit, hide/collapse, hover, screenshot and exports come
# from the shared helper (``UmlInteract``), which ``with_interact`` puts in front of this.
_SCRIPT = """(() => {
  "use strict";
  const main = document.querySelector("main"), stage = document.getElementById("stage");
  const svg = stage.querySelector("svg"), root = document.documentElement;
  const graph = JSON.parse(document.getElementById("graph").textContent);
  if (window.self !== window.top) root.dataset.embedded = "1";
  if (root.dataset.auto === "1" && window.matchMedia("(prefers-color-scheme: light)").matches) root.dataset.theme = "light";
  const passport = document.getElementById("passport");
  const PANEL = 300;  // room kept for the detail panel on the right while it is open
  let ix = null;
  // Re-fit around the panel, unless the reader has zoomed or panned on purpose.
  const refit = () => { if (ix && ix.fitted) ix.fit(); };

  // ---- graph: reach, focus and shortest path -----------------------------------------
  const nodes = new Map(graph.nodes.map((n) => [n.id, n]));
  const out = new Map(), inn = new Map();
  graph.nodes.forEach((n) => { out.set(n.id, []); inn.set(n.id, []); });
  graph.edges.forEach((e) => { out.get(e.from)?.push(e); inn.get(e.to)?.push(e); });
  const nodeEls = new Map([...svg.querySelectorAll(".node")].map((g) => [g.dataset.id, g]));
  const edgeEls = [...svg.querySelectorAll(".edge")];
  const groupEls = [...svg.querySelectorAll(".gwrap")];
  const reach = (id, next) => {
    const seen = new Set(), todo = [id];
    while (todo.length) for (const e of next.get(todo.pop()) || []) {
      const other = next === out ? e.to : e.from;
      if (!seen.has(other) && other !== id) { seen.add(other); todo.push(other); }
    }
    return seen;
  };
  const shortest = (a, b, directed) => {
    const prev = new Map([[a, null]]), queue = [a];
    while (queue.length) {
      const cur = queue.shift();
      if (cur === b) break;
      const hops = [...(out.get(cur) || []).map((e) => e.to), ...(directed ? [] : (inn.get(cur) || []).map((e) => e.from))];
      for (const nx of hops) if (!prev.has(nx)) { prev.set(nx, cur); queue.push(nx); }
    }
    if (!prev.has(b)) return null;
    const route = [];
    for (let c = b; c !== null; c = prev.get(c)) route.unshift(c);
    return route;
  };
  let selected = null;
  const show = (keepNodes, keepEdge, onNodes = new Set(), onEdge = () => false) => {
    nodeEls.forEach((el, id) => {
      el.classList.toggle("dim", !keepNodes.has(id));
      el.classList.toggle("sel", id === selected);
      el.classList.toggle("on", onNodes.has(id));
    });
    edgeEls.forEach((el) => {
      el.classList.toggle("dim", !keepEdge(el.dataset.from, el.dataset.to));
      el.classList.toggle("on", onEdge(el.dataset.from, el.dataset.to));
    });
    groupEls.forEach((el) => {
      const g = graph.groups.find((q) => q.id === el.dataset.id);
      el.classList.toggle("dim", !(g && g.nodes.some((id) => keepNodes.has(id))));
    });
  };
  const clear = () => {
    selected = null;
    [...nodeEls.values(), ...edgeEls, ...groupEls].forEach((el) => el.classList.remove("dim", "sel", "on"));
    passport.hidden = true;
    refit();
  };
  const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
  const list = (title, edges, pick) => {
    const box = document.createDocumentFragment();
    box.append(el("div", `${title} · ${edges.length}`, "kicker"));
    const ul = el("ul");
    edges.forEach((e) => {
      const li = el("li"), b = el("button", (nodes.get(pick(e)) || {}).name || pick(e));
      b.type = "button"; b.addEventListener("click", () => focus(pick(e)));
      li.append(b); ul.append(li);
    });
    box.append(ul);
    return box;
  };
  const closer = () => { const c = el("button", "×", "close"); c.type = "button"; c.setAttribute("aria-label", "Close"); c.addEventListener("click", clear); return c; };
  function focus(id) {
    const n = nodes.get(id);
    if (!n) return;
    selected = id;
    const up = reach(id, inn), down = reach(id, out), keep = new Set([id, ...up, ...down]);
    show(keep, (a, b) => keep.has(a) && keep.has(b));
    passport.replaceChildren(closer(), el("div", n.kind || "Node", "kicker"), el("h2", n.name));
    if (n.role) passport.append(el("p", n.role, "sub"));
    const chips = el("div", undefined, "chips");
    (n.path ? n.path.split(" › ") : []).forEach((g) => chips.append(el("span", g, "chip")));
    if (n.tag) chips.append(el("span", n.tag, "chip"));
    if (chips.childNodes.length) passport.append(chips);
    const r = el("div", undefined, "reach"), a = el("div", "Upstream"), d = el("div", "Downstream");
    a.append(el("b", String(up.size))); d.append(el("b", String(down.size))); r.append(a, d);
    passport.append(r, list("Outgoing", out.get(id), (e) => e.to), list("Incoming", inn.get(id), (e) => e.from));
    passport.hidden = false;
    refit();
  }
  function trace(a, b) {
    const route = shortest(a, b, true) || shortest(a, b, false);
    if (!route) { focus(b); return; }
    const keep = new Set(route), pairs = new Set(route.slice(1).map((v, i) => route[i] + ">" + v));
    selected = b;
    const onPath = (f, t) => pairs.has(f + ">" + t) || pairs.has(t + ">" + f);
    show(keep, onPath, keep, onPath);
    const steps = route.length - 1;
    const via = (f, t) => (graph.edges.find((e) => (e.from === f && e.to === t) || (e.from === t && e.to === f)) || {}).label;
    const ol = el("ol", undefined, "steps");
    route.forEach((id, i) => {
      const li = el("li");
      li.append(el("span", String(i + 1), "n"), el("span", nodes.get(id).name, "chip"));
      const label = i < steps ? via(id, route[i + 1]) : "";
      if (label) li.append(el("span", `→ ${label}`, "via"));
      ol.append(li);
    });
    passport.replaceChildren(closer(), el("div", `Shortest path · ${steps} step${steps === 1 ? "" : "s"}`, "kicker"),
      el("h2", `${nodes.get(a).name} → ${nodes.get(b).name}`), ol);
    passport.hidden = false;
    refit();
  }

  // ---- click: focus a node, shift+click a second for the path (a drag never clicks) ----
  main.addEventListener("click", (e) => {
    const t = e.target;
    if (!t.closest || passport.contains(t) || t.closest(".ix-ui,.legend-entry")) return;
    const hit = t.closest(".node");
    const id = hit && hit.dataset.id;
    if (!id) { clear(); return; }
    if (e.shiftKey && selected && selected !== id) trace(selected, id); else focus(id);
  });

  // ---- page controls: theme, live edges, preset ----------------------------------------
  const theme = document.getElementById("theme");
  const label = () => { theme.textContent = root.dataset.theme === "dark" ? "Light" : "Dark"; };
  theme.addEventListener("click", () => { root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark"; label(); });
  const live = document.getElementById("live");
  const setLive = (on) => { stage.classList.toggle("live", on); live.setAttribute("aria-pressed", String(on)); };
  live.addEventListener("click", () => setLive(!stage.classList.contains("live")));
  const preset = document.getElementById("preset");
  if (preset) preset.addEventListener("change", () => { root.dataset.preset = preset.value; });

  // ---- shared controls: zoom, fit, hide/collapse, hover, screenshot, export -----------
  // a group whose parent is hidden by its category goes too (the helper only follows collapse)
  const wraps = [...svg.querySelectorAll("[data-ix-group]")];
  const byId = new Map(wraps.map((g) => [g.dataset.ixGroup, g]));
  ix = UmlInteract.create({
    main, stage, toolbar: document.querySelector(".toolbar"), name: document.title,
    inset: () => (passport.hidden || main.clientWidth < 640 ? 0 : PANEL),
    noPan: "#passport", maxFit: 1.6,
    cats: graph.cats || [], catsTitle: graph.catsTitle || "Categories",
    onEscape: clear, onReset: clear,
    onChange: () => wraps.forEach((g) => {
      const up = byId.get(g.dataset.ixIn || "");
      if (up && up.classList.contains("ix-hidden")) g.classList.add("ix-hidden");
    }),
    save: () => ({ preset: root.dataset.preset || "", live: stage.classList.contains("live") }),
    restore: (x) => {
      if (!x) return;
      if (x.preset && preset) { root.dataset.preset = x.preset; preset.value = x.preset; }
      setLive(!!x.live);
    },
  });
  svg.querySelectorAll(".legend-entry").forEach((g) => ix.bindLegend(g, g.dataset.key));
  label();
  window.__diagram = { focus, trace, clear, get selected() { return selected; } };
})();"""

#: the page's one script: the shared helper first, then the page's own code
SCRIPT = with_interact(_SCRIPT)
#: the page's stylesheet before the skin's palettes and diagram rules
PAGE_CSS = _PAGE_CSS + INTERACT_CSS


def _hash(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode(
        "ascii"
    )


def json_for_script(data: Any) -> str:
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=True)
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def graph_of(spec: Spec, skin: Skin) -> dict[str, Any]:
    """The data the page needs for the detail panel, focus, path tracing and the legend."""
    groups = {g.id: g for g in spec.groups}

    def descends(group_id: str | None, ancestor: str) -> bool:
        cursor = groups.get(group_id) if group_id else None
        while cursor is not None:
            if cursor.id == ancestor:
                return True
            cursor = groups.get(cursor.parent) if cursor.parent else None
        return False

    # one legend category per group style in use, coloured like the skin draws it
    tones = {style: tone for style, tone, _count in legend_counts(spec, skin)}
    for g in spec.groups:
        tones.setdefault(g.style, skin.group_tone(g) or "gray")
    return {
        "nodes": [
            {
                "id": n.id,
                "name": n.name,
                "role": n.role,
                "tag": n.tag,
                "path": " › ".join(group_trail(spec, n.group)),
                "kind": groups[n.group].style.title() if n.group else "Node",
            }
            for n in spec.nodes
        ],
        "edges": [
            {"from": e.source, "to": e.target, "label": e.label, "step": e.step}
            for e in spec.edges
        ],
        "groups": [
            {"id": g.id, "nodes": [n.id for n in spec.nodes if descends(n.group, g.id)]}
            for g in spec.groups
        ],
        "cats": [
            {"key": style, "label": style_name(style), "color": f"var(--{tone})"}
            for style, tone in tones.items()
        ],
        "catsTitle": "Group styles",
    }


def shell(
    *,
    title: str,
    subtitle: str,
    theme: str,
    auto: bool,
    preset: str,
    svg: str,
    css: str,
    skin: Skin,
    graph: dict[str, Any],
    meta: str,
) -> str:
    """The page around a diagram SVG. ``css`` is the diagram's own stylesheet."""
    style = PAGE_CSS + vars_css(skin) + css
    csp = (
        "default-src 'none'; "
        f"script-src 'sha256-{_hash(SCRIPT)}'; "
        f"style-src 'sha256-{_hash(style)}'; "
        "img-src data: blob:; base-uri 'none'; form-action 'none'"
    )
    options = "".join(
        f'<option value="{escape(name)}"{" selected" if name == preset else ""}>{escape(name.title())}</option>'
        for name in skin.presets
    )
    picker = (
        f'<select id="preset" aria-label="Preset">{options}</select>'
        if skin.presets
        else ""
    )
    preset_attr = f' data-preset="{escape(preset)}"' if preset else ""
    return (
        "<!doctype html>\n"
        f'<html lang="en" data-theme="{theme}" data-auto="{"1" if auto else "0"}"{preset_attr}>'
        '<head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<meta http-equiv="Content-Security-Policy" content="{escape(csp, quote=True)}">'
        f"<title>{escape(title)}</title><style>{style}</style></head><body>"
        f'<header><div class="ident"><h1>{escape(title)}</h1><span class="meta">{escape(subtitle or meta)}</span></div>'
        '<div class="toolbar" role="toolbar" aria-label="Viewer controls">'
        f'{picker}<button id="live" type="button" aria-pressed="false">Live</button>'
        '<button id="theme" type="button">Theme</button></div></header>'
        f'<main><div id="stage">{svg}</div>'
        '<aside id="passport" hidden aria-live="polite"></aside>'
        '<div class="hint">Click a node to focus · Shift+click another for the shortest path · Esc clears</div></main>'
        f'<script type="application/json" id="graph">{json_for_script(graph)}</script>'
        # the one script stays last in <body>: the HTML export is the page as served
        f"<script>{SCRIPT}</script></body></html>\n"
    )


def page(spec: Spec, lay: Layout, skin: Skin) -> str:
    theme = resolve_theme(spec)
    svg, css = svg_parts(spec, lay, skin, theme=theme, live=True)
    return shell(
        title=spec.title,
        subtitle=spec.subtitle,
        theme=theme,
        auto=spec.theme == "auto",
        preset=spec.preset,
        svg=svg,
        css=css,
        skin=skin,
        graph=graph_of(spec, skin),
        meta=f"{skin.name} · {spec.direction} · {len(spec.nodes)} nodes",
    )
