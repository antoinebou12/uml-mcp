/* Dependency graph page: tree and graph views, collapse, search, kind filters, a detail
 * card with the path from the project, and the theme switch. Pan and zoom, hiding kinds,
 * hover, the screenshot, the exports and the MCP App viewer bridge come from the shared
 * UmlInteract helper inlined above this script.
 *
 * Text only ever goes in through textContent. No network: documentation links open via
 * the host (inside the MCP App viewer) or window.open.
 */
(() => {
  "use strict";
  const doc = document.documentElement;
  if (window.self !== window.top) doc.dataset.embedded = "1";
  const data = JSON.parse(document.getElementById("deps-data").textContent);
  const N = data.nodes, E = data.edges, ROOT = 0, NS = "http://www.w3.org/2000/svg";
  const KINDS = ["runtime", "peer", "optional", "dev"];
  const main = document.querySelector("main"), svg = document.getElementById("canvas");
  const vp = document.getElementById("viewport"), card = document.getElementById("card");
  const search = document.getElementById("search"), found = document.getElementById("found");
  const $ = (id) => document.getElementById(id);

  // ---- graph ------------------------------------------------------------------------
  const out = N.map(() => []), inn = N.map(() => []), kids = N.map(() => []);
  E.forEach((e, k) => { out[e.f].push(k); inn[e.t].push(k); });
  N.forEach((n, i) => { if (n.p >= 0) kids[n.p].push(i); });
  const versions = new Map();
  N.forEach((n, i) => { if (i === ROOT) return; const key = n.name.toLowerCase(); if (!versions.has(key)) versions.set(key, []); versions.get(key).push(i); });
  const dup = (i) => i !== ROOT && versions.get(N[i].name.toLowerCase()).length > 1;
  const size = N.map(() => 0);  // tree descendants; parents always come before children
  for (let i = N.length - 1; i > 0; i--) size[N[i].p] += size[i] + 1;
  const ancestors = (i) => { const a = []; for (let c = N[i].p; c >= 0; c = N[c].p) a.push(c); return a; };
  const pathTo = (i) => [i, ...ancestors(i)].reverse();

  const state = { view: "tree", hidden: new Set(), collapsed: new Set(), selected: -1, matches: [] };
  if (N.length > 60) N.forEach((n, i) => { if (n.d >= 2 && kids[i].length) state.collapsed.add(i); });
  // a page saved with Export > HTML reopens with its view, collapsed packages and filters
  const saved = UmlInteract.saved;
  if (saved && saved.v === 1) {
    (saved.hidden || []).forEach((k) => { if (KINDS.includes(k)) state.hidden.add(k); });
    const extra = saved.extra || {};
    if (extra.view === "force") state.view = "force";
    if (Array.isArray(extra.collapsed)) state.collapsed = new Set(extra.collapsed.filter((i) => i > 0 && i < N.length));
  }
  const shown = (i) => i === ROOT || !state.hidden.has(N[i].kind);

  // ---- drawing helpers --------------------------------------------------------------
  const ctx = document.createElement("canvas").getContext("2d");
  const FONT = "11.5px system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";
  const LIC_FONT = "9.5px system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif";
  const measure = (text, font) => { ctx.font = font; return ctx.measureText(text).width; };
  const label = (i) => { const n = N[i]; return n.version ? `${n.name}@${n.version}` : (n.req ? `${n.name} ${n.req}` : n.name); };
  const short = (text, max) => text.length > max ? text.slice(0, max - 1) + "…" : text;
  const lic = (n) => short(n.license, 12);
  const DUP_W = 22;  // room for the ×N mark inside the pill, never on the edges beside it
  const widths = new Map();
  const pillW = (i) => {
    if (!widths.has(i)) {
      const n = N[i];
      let w = (i === ROOT ? 22 : 30) + measure(short(label(i), 46), FONT);
      if (n.license) w += 16 + measure(lic(n), LIC_FONT);
      widths.set(i, Math.ceil(Math.min(w, 380) + (dup(i) ? DUP_W : 0)));
    }
    return widths.get(i);
  };
  const make = (tag, attrs, parent, text) => {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  };
  const nodeClass = (i) => ["node", i === ROOT ? "root" : "k-" + N[i].kind, dup(i) ? "dup" : ""].join(" ").trim();
  let nodeEls = new Map(), edgeEls = [], pos = new Map();

  function info(i, closed) {
    const n = N[i], lines = [];
    lines.push(n.version ? `version ${n.version}` : n.req ? `requested ${n.req}` : "version not pinned");
    lines.push(i === ROOT ? "the project" : `${n.kind} dependency · ${n.d === 1 ? "direct" : "level " + n.d}`);
    if (n.license) lines.push(`licence ${n.license}`);
    lines.push(`depends on ${out[i].length} · required by ${inn[i].length}`);
    if (dup(i)) lines.push(`${versions.get(n.name.toLowerCase()).length} versions in the tree`);
    if (closed) lines.push(`${size[i]} packages folded below`);
    return lines.join("\n");
  }
  function nodeGroup(parent, i, x, y, closed) {
    const n = N[i];
    const g = make("g", { class: nodeClass(i), transform: `translate(${x},${y})`, "data-i": i, tabindex: 0, role: "button",
      "aria-label": `${label(i)}${i === ROOT ? ", project" : ", " + n.kind}`,
      "data-ix-node": String(i), "data-ix-label": label(i), "data-ix-info": info(i, closed) }, parent);
    if (i !== ROOT) g.setAttribute("data-ix-cat", n.kind);
    nodeEls.set(i, g);
    return g;
  }
  function edgePath(parent, f, t, kind, d) {
    const e = E[out[f].find((k2) => E[k2].t === t)];
    const el = make("path", { class: "edge e-" + kind, d, "data-ix-from": String(f), "data-ix-to": String(t),
      "data-ix-info": [e && e.r ? "requests " + e.r : "", kind + " dependency"].filter(Boolean).join("\n") }, parent);
    edgeEls.push({ el, f, t });
  }

  // ---- tree view ----------------------------------------------------------------------
  function layoutTree() {
    const open = new Set();
    state.matches.slice(0, 200).forEach((m) => ancestors(m).forEach((a) => open.add(a)));
    const vk = new Map();
    const visibleKids = (i) => {
      if (!vk.has(i)) vk.set(i, state.collapsed.has(i) && !open.has(i) ? [] : kids[i].filter(shown));
      return vk.get(i);
    };
    const order = [], stack = [ROOT];
    while (stack.length) {
      const i = stack.pop(); order.push(i);
      const k = visibleKids(i);
      for (let j = k.length - 1; j >= 0; j--) stack.push(k[j]);
    }
    const wide = [];
    order.forEach((i) => { wide[N[i].d] = Math.max(wide[N[i].d] || 0, pillW(i)); });
    const cols = []; let x = 0;
    for (let d = 0; d < wide.length; d++) { cols[d] = x; x += (wide[d] || 0) + 70; }
    const y = new Map(); let row = 0;
    order.forEach((i) => { if (!visibleKids(i).length) y.set(i, row++ * 30); });
    for (let k = order.length - 1; k >= 0; k--) {
      const i = order[k], c = visibleKids(i);
      if (c.length) y.set(i, (y.get(c[0]) + y.get(c[c.length - 1])) / 2);
    }
    return { order, x: (i) => cols[N[i].d], y: (i) => y.get(i), visibleKids, open };
  }

  function drawTree() {
    const L = layoutTree();
    const edges = make("g", { class: "edges" }, vp), nodes = make("g", { class: "nodes" }, vp);
    const kindOf = new Map(E.map((e) => [e.f + ">" + e.t, e.k]));
    L.order.forEach((i) => {
      const x = L.x(i), y = L.y(i), w = pillW(i), n = N[i];
      pos.set(i, [x + w / 2, y]);
      if (i !== ROOT) {
        const p = n.p, x1 = L.x(p) + pillW(p) + 11, y1 = L.y(p), mid = (x1 + x) / 2;
        edgePath(edges, p, i, kindOf.get(p + ">" + i) || n.kind, `M${x1},${y1} C${mid},${y1} ${mid},${y} ${x},${y}`);
      }
      const all = kids[i].filter(shown), closed = all.length > 0 && !L.visibleKids(i).length;
      const g = nodeGroup(nodes, i, x, y - 11, closed);
      make("rect", { class: "pill", width: w, height: 22, rx: 11 }, g);
      if (i !== ROOT) make("circle", { class: "dot", cx: 11, cy: 11, r: 4 }, g);
      make("text", { class: "name", x: i === ROOT ? 11 : 20, y: 15 }, g, short(label(i), 46));
      let end = w;
      if (n.license) {
        const bw = 8 + measure(lic(n), LIC_FONT);
        end = w - bw - 4;
        make("rect", { class: "badge", x: end, y: 4, width: bw, height: 14, rx: 7 }, g);
        make("text", { class: "lic", x: w - bw, y: 14.5 }, g, lic(n));
      }
      if (dup(i)) make("text", { class: "dupmark", x: end - DUP_W + 3, y: 15 }, g, "×" + versions.get(n.name.toLowerCase()).length);
      if (all.length) {
        const t = make("g", { class: "toggle", transform: `translate(${w + 11},11)`, "data-toggle": i, role: "button",
          "aria-label": closed ? `Expand ${label(i)} (${size[i]} packages)` : `Collapse ${label(i)}` }, g);
        make("circle", { r: 8 }, t);
        make("text", { y: 4 }, t, closed ? "+" : "−");
        if (closed) make("text", { class: "more", x: w + 23, y: 15 }, g, String(size[i]));
      }
    });
  }

  // ---- graph view ---------------------------------------------------------------------
  // Positions and name placement come from the server (layout.graph_view): rings by level,
  // every name at a spot clear of other names, dots and lines. Hiding a kind only removes
  // items, so what is left never overlaps either.
  function drawGraph() {
    const edges = make("g", { class: "edges" }, vp), nodes = make("g", { class: "nodes" }, vp);
    E.forEach((e) => {
      if (!shown(e.f) || !shown(e.t)) return;
      const a = N[e.f], b = N[e.t];
      edgePath(edges, e.f, e.t, e.k, `M${a.gx},${a.gy} L${b.gx},${b.gy}`);
    });
    N.forEach((n, i) => {
      if (!shown(i)) return;
      pos.set(i, [n.gx, n.gy]);
      const g = nodeGroup(nodes, i, n.gx, n.gy, false);
      if (i === ROOT) {
        make("rect", { class: "pill", x: -n.gw / 2, y: -11, width: n.gw, height: 22, rx: 11 }, g);
        make("text", { class: "name", x: 0, y: 4, "text-anchor": "middle" }, g, short(label(i), 46));
        return;
      }
      make("circle", { class: "fdot", r: n.gr }, g);
      if (n.la) make("text", { class: "flabel", x: n.lx - n.gx, y: n.ly - n.gy, "text-anchor": n.la }, g, short(n.name, 28));
    });
  }

  // ---- render, highlight ------------------------------------------------------------
  let box = { x: 0, y: 0, w: 1, h: 1 }, cur = { k: 1, x: 0, y: 0 };
  function draw() {
    vp.replaceChildren(); nodeEls = new Map(); edgeEls = []; pos = new Map();
    if (state.view === "tree") drawTree(); else drawGraph();
    const b = vp.getBBox();
    box = { x: b.x, y: b.y, w: Math.max(1, b.width), h: Math.max(1, b.height) };
    paint();
    if (window.__ix) window.__ix.refresh();
  }
  function paint() {
    const path = state.selected >= 0 ? new Set(pathTo(state.selected)) : null;
    const hits = new Set(state.matches), focus = !!path || hits.size > 0;
    nodeEls.forEach((g, i) => {
      g.classList.toggle("sel", i === state.selected);
      g.classList.toggle("path", !!path && path.has(i));
      g.classList.toggle("match", hits.has(i));
      g.classList.toggle("dim", focus && !(path && path.has(i)) && !hits.has(i));
    });
    edgeEls.forEach(({ el, f, t }) => {
      const on = !!path && path.has(f) && path.has(t) && N[t].p === f;
      el.classList.toggle("path", on);
      el.classList.toggle("dim", focus && !on);
    });
  }

  // ---- zoom and pan (the helper drives the transform) ---------------------------------
  const area = () => {
    const r = main.getBoundingClientRect();
    const side = !card.hidden && r.width >= 720 ? card.offsetWidth + 24 : 0;
    const below = !card.hidden && r.width < 720 ? card.offsetHeight + 8 : 0;
    return { w: Math.max(120, r.width - side), h: Math.max(120, r.height - below) };
  };
  const toScreen = (p, k, x, y) => [(p[0] - box.x) * k + x, (p[1] - box.y) * k + y];
  function fit(floor) {
    ix.fit();
    if (!floor || ix.scale >= floor) return;
    // too big to read when fitted: show it at a readable scale, the project on the left
    const { w, h } = area(), pad = 20, [rx, ry] = pos.get(ROOT) || [0, 0];
    const k = floor, x = state.view === "tree" ? pad : w / 2 - (rx - box.x) * k;
    ix.setView({ k, x, y: h / 2 - (ry - box.y) * k });
  }
  function reveal(i, closer) {
    const p = pos.get(i); if (!p) return;
    let { k, x, y } = cur;
    const zoomIn = closer && k < 0.55;
    if (zoomIn) k = 0.85;
    // centre the package when zoomed in for it, or when it is off screen or under the card
    const { w, h } = area(), [sx, sy] = toScreen(p, k, x, y);
    if (zoomIn || sx < 20 || sx > w - 20 || sy < 20 || sy > h - 20) { x = w / 2 - (p[0] - box.x) * k; y = h / 2 - (p[1] - box.y) * k; }
    if (k !== cur.k || x !== cur.x || y !== cur.y) ix.setView({ k, x, y });
  }

  // clicks: the helper swallows the click that ends a drag
  svg.addEventListener("click", (e) => {
    const t = e.target instanceof Element ? e.target : null;
    const toggle = t && t.closest("[data-toggle]"), node = t && t.closest("[data-i]");
    if (toggle) flip(+toggle.getAttribute("data-toggle"));
    else if (node) select(+node.getAttribute("data-i"));
    else clear();
  });
  svg.addEventListener("keydown", (e) => {
    const node = e.target instanceof Element && e.target.closest("[data-i]");
    if (!node) return;
    const i = +node.getAttribute("data-i");
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(i); }
    else if ((e.key === "ArrowRight" || e.key === "ArrowLeft") && state.view === "tree" && kids[i].length) {
      e.preventDefault();
      if ((e.key === "ArrowRight") === state.collapsed.has(i)) flip(i);
    }
  });

  // ---- actions --------------------------------------------------------------------------
  function flip(i) {
    if (state.collapsed.has(i)) state.collapsed.delete(i); else state.collapsed.add(i);
    draw();
    const g = nodeEls.get(i); if (g) g.focus({ preventScroll: true });
  }
  function select(i, opts) {
    if (i < 0 || i >= N.length) return;
    [i, ...ancestors(i)].forEach((a) => { if (a !== ROOT && state.hidden.has(N[a].kind)) ix.setCat(N[a].kind, true); });
    const redraw = state.view === "tree" && ancestors(i).some((a) => state.collapsed.has(a));
    ancestors(i).forEach((a) => state.collapsed.delete(a));
    state.selected = i;
    if (redraw) draw(); else paint();
    showCard(i);
    reveal(i, !!(opts && opts.reveal));
  }
  function clear() {
    state.selected = -1; card.hidden = true; paint();
  }

  // ---- detail card ------------------------------------------------------------------
  const div = (cls, text) => { const d = document.createElement("div"); if (cls) d.className = cls; if (text !== undefined) d.textContent = text; return d; };
  function linkList(title, items) {
    const frag = document.createDocumentFragment();
    if (!items.length) return frag;
    frag.append(div("h", `${title} · ${items.length}`));
    const list = div("list");
    items.slice(0, 60).forEach(([j, via]) => {
      const b = document.createElement("button"); b.type = "button"; b.textContent = label(j);
      if (via) { const s = document.createElement("span"); s.className = "via"; s.textContent = via; b.append(s); }
      b.addEventListener("click", () => select(j, { reveal: true }));
      list.append(b);
    });
    if (items.length > 60) list.append(div("more", `and ${items.length - 60} more`));
    frag.append(list);
    return frag;
  }
  function openLink(url) {
    if (!/^https:\/\/[^\s"'<>]+$/.test(url || "")) return;
    if (window.parent !== window) {
      window.parent.postMessage({ type: "uml-mcp/open-link", url }, "*");
      if (UmlInteract.bridged) return;
    }
    window.open(url, "_blank", "noopener,noreferrer");
  }
  function showCard(i) {
    const n = N[i], body = $("card-body");
    body.replaceChildren();
    $("card-kind").textContent = i === ROOT ? "Project" : `${n.kind} dependency${n.group ? " · " + n.group : ""}`;
    $("card-dot").className = "dot " + (i === ROOT ? "root" : "k-" + n.kind);
    $("card-title").textContent = n.name;
    const facts = div("facts");
    const fact = (name, value) => { if (!value) return; const r = div("fact"); r.append(div("k", name), div("v", value)); facts.append(r); };
    fact("Version", n.version || "not pinned");
    const asked = inn[i].map((k2) => E[k2].r).filter(Boolean);
    fact("Requested", [...new Set(asked)].join(", "));
    fact("Licence", n.license);
    fact("Registry", n.eco === "pypi" ? "PyPI" : n.eco === "npm" ? "npm" : "");
    fact("Extras", n.extras);
    fact("Marker", n.marker);
    fact("Level", i === ROOT ? "" : n.d === 1 ? "direct" : `transitive (level ${n.d})`);
    body.append(facts);
    if (i !== ROOT) body.append(div("h", "Path from the project"), div("trail", pathTo(i).map((j) => N[j].name).join(" › ")));
    const others = dup(i) ? versions.get(n.name.toLowerCase()).filter((j) => j !== i) : [];
    if (others.length) {
      body.append(div("warn", `${others.length + 1} versions of ${n.name} in the tree`));
      body.append(linkList("Other versions", others.map((j) => [j, ""])));
    }
    body.append(linkList("Required by", inn[i].map((k2) => [E[k2].f, E[k2].r])));
    body.append(linkList("Depends on", out[i].map((k2) => [E[k2].t, E[k2].r])));
    const docs = $("card-docs");
    docs.hidden = !n.docs;
    docs.onclick = () => openLink(n.docs);
    card.hidden = false;
  }
  $("card-close").addEventListener("click", clear);

  // ---- search -----------------------------------------------------------------------
  function runSearch(fromInput) {
    const q = search.value.trim().toLowerCase();
    state.matches = q ? N.map((n, i) => i).filter((i) => i !== ROOT && (N[i].name.toLowerCase().includes(q) || label(i).toLowerCase().includes(q))) : [];
    found.textContent = q ? (state.matches.length ? `${state.matches.length} found` : "none") : "";
    if (fromInput) draw();
  }
  search.addEventListener("input", () => runSearch(true));
  search.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && state.matches.length) { e.preventDefault(); select(state.matches[0], { reveal: true }); }
    if (e.key === "Escape") { search.value = ""; runSearch(true); }
  });

  // ---- toolbar ----------------------------------------------------------------------
  function setView(view) {
    state.view = view;
    ["tree", "graph"].forEach((v) => $("view-" + v).setAttribute("aria-pressed", String(v === (view === "tree" ? "tree" : "graph"))));
    doc.dataset.view = view;
    draw(); fit(view === "tree" ? 0.75 : 0.35);
  }
  $("view-tree").addEventListener("click", () => setView("tree"));
  $("view-graph").addEventListener("click", () => setView("force"));
  $("expand").addEventListener("click", () => { state.collapsed.clear(); draw(); fit(0.75); });
  $("collapse").addEventListener("click", () => {
    N.forEach((n, i) => { if (n.d >= 1 && kids[i].length) state.collapsed.add(i); });
    draw(); fit(0.75);
  });
  const themeBtn = $("theme");
  const syncTheme = () => { themeBtn.setAttribute("aria-label", doc.dataset.theme === "dark" ? "Switch to light theme" : "Switch to dark theme"); };
  themeBtn.addEventListener("click", () => { doc.dataset.theme = doc.dataset.theme === "dark" ? "light" : "dark"; syncTheme(); });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.activeElement !== search) clear();
    if (e.key === "/" && document.activeElement !== search) { e.preventDefault(); search.focus(); }
  });

  // ---- export -----------------------------------------------------------------------
  // A standalone SVG with the theme's own stylesheet: the whole drawing (title on top), or
  // the current view as on screen. Hidden kinds and the helper's controls are left out.
  function svgExport(current) {
    const pad = 24, head = current ? 0 : 44;
    const frame = current ? [0, 0, svg.clientWidth, svg.clientHeight]
      : [box.x - pad, box.y - pad - head, box.w + pad * 2, box.h + pad * 2 + head].map((v) => Math.round(v));
    const clone = svg.cloneNode(true);
    clone.removeAttribute("id"); clone.setAttribute("xmlns", NS); clone.setAttribute("role", "img");
    clone.setAttribute("viewBox", frame.join(" ")); clone.setAttribute("width", frame[2]); clone.setAttribute("height", frame[3]);
    clone.setAttribute("class", "deps-svg " + doc.dataset.theme);
    const view = clone.querySelector("#viewport"); view.removeAttribute("id");
    if (!current) view.removeAttribute("transform");
    clone.querySelectorAll(".ix-hidden,.ix-ui").forEach((e) => e.remove());
    clone.querySelectorAll(".dim,.sel,.path,.match,.ix-rel,.ix-hover").forEach((e) => e.classList.remove("dim", "sel", "path", "match", "ix-rel", "ix-hover"));
    clone.querySelectorAll("[tabindex]").forEach((e) => { e.removeAttribute("tabindex"); e.removeAttribute("role"); });
    const style = make("style", {}, null, data.css[doc.dataset.theme]);
    const bg = make("rect", { class: "bg", x: frame[0], y: frame[1], width: frame[2], height: frame[3] });
    clone.prepend(style, bg);
    if (!current) clone.insertBefore(make("text", { class: "title", x: frame[0] + pad, y: frame[1] + 32 }, null, data.title), bg.nextSibling);
    return { text: new XMLSerializer().serializeToString(clone), w: frame[2], h: frame[3] };
  }

  // ---- start ------------------------------------------------------------------------
  if (doc.dataset.theme === "auto") doc.dataset.theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  doc.dataset.view = state.view;
  ["tree", "graph"].forEach((v) => $("view-" + v).setAttribute("aria-pressed", String(v === (state.view === "tree" ? "tree" : "graph"))));
  draw();
  let ready = false;
  const ix = UmlInteract.create({
    main, scope: main, content: () => svg, toolbar: document.querySelector(".toolbar"), name: data.title,
    size: () => [box.w, box.h], padding: 20, maxFit: 1.5, minZoom: 0.03, maxZoom: 6,
    inset: () => (!card.hidden && main.getBoundingClientRect().width >= 720 ? card.offsetWidth + 24 : 0),
    transform: (k, x, y) => { cur = { k, x, y }; vp.setAttribute("transform", `translate(${x - box.x * k},${y - box.y * k}) scale(${k})`); },
    noPan: "#card,.legend,.notice",
    cats: KINDS.map((k) => ({ key: k, label: k, color: `var(--${k})` })), catsTitle: "Kinds",
    svgText: () => svgExport(false).text,
    viewSvgText: () => svgExport(true).text,
    onChange: (s) => {
      if (!ready) return;
      const next = new Set(s.hidden);
      if (next.size === state.hidden.size && [...next].every((k) => state.hidden.has(k))) return;
      state.hidden = next;
      if (state.selected >= 0 && !pathTo(state.selected).every(shown)) clear();
      draw();
    },
    // dependencies and dependents light up too, also those the tree draws no line to
    onHover: (el) => {
      if (!el.hasAttribute("data-ix-node")) return;
      const i = +el.getAttribute("data-ix-node");
      out[i].concat(inn[i]).forEach((k2) => {
        const j = E[k2].f === i ? E[k2].t : E[k2].f, g = nodeEls.get(j);
        if (g) g.classList.add("ix-rel");
      });
    },
    save: () => ({ view: state.view, collapsed: [...state.collapsed] }),
    onReset: () => { if (state.selected >= 0) clear(); },
  });
  ready = true;
  document.querySelectorAll("button[data-kind]").forEach((b) => ix.bindLegend(b, b.dataset.kind));
  document.querySelectorAll(".legend [data-legend]").forEach((s) => ix.bindLegend(s, s.dataset.legend));
  syncTheme();
  if (!(saved && saved.view)) fit(state.view === "tree" ? 0.75 : 0.35);
  window.__deps = {
    state, select, clear, flip, setView, fit, svgExport, ix,
    htmlExport: () => ix.htmlText(),
    get scale() { return ix.scale; }, index: (id) => N.findIndex((n) => n.id === id),
    visible: () => [...nodeEls.keys()].map((i) => N[i].id),
  };
})();
