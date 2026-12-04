/* The agent-trace page: waterfall and flow views, folding, detail card, critical path and
 * themes. Pan/zoom, Fit, Reset, the Show menu (kinds and folds), hover, Screenshot, Export
 * and the MCP App bridge come from the shared helper (UmlInteract) above this script.
 *
 * Every string from the trace reaches the page as JSON and is shown with textContent,
 * never as markup. Links open only for https URLs, through the host when embedded.
 */
(() => {
  "use strict";
  const root = document.documentElement, main = document.querySelector("main");
  const stage = document.getElementById("stage");
  const data = JSON.parse(document.getElementById("trace").textContent);
  const exportCss = JSON.parse(document.getElementById("export-css").textContent);
  const steps = new Map(data.steps.map((s) => [s.id, s]));
  const views = { waterfall: document.getElementById("waterfall"), flow: document.getElementById("flow") };
  const critical = new Set(data.critical);
  const SVGNS = "http://www.w3.org/2000/svg";
  let view = "waterfall", selected = null, ix = null, folded = new Set();
  if (window.self !== window.top) root.dataset.embedded = "1";

  const $ = (id) => document.getElementById(id);
  const el = (tag, text, cls) => {
    const e = document.createElement(tag);
    if (text !== undefined && text !== null) e.textContent = String(text);
    if (cls) e.className = cls;
    return e;
  };
  const esc = (v) => (window.CSS && CSS.escape ? CSS.escape(v) : String(v).replace(/["\\]/g, "\\$&"));
  const rowsOf = (svg) => [...svg.querySelectorAll("g.row, g.msg")];
  const fmtMs = (ms) => {
    if (ms < 1) return ms ? ms.toFixed(2) + " ms" : "0 ms";
    if (ms < 1000) return Math.round(ms) + " ms";
    if (ms < 60000) return (ms / 1000).toFixed(2) + " s";
    const m = Math.floor(ms / 60000);
    return m + "m " + ((ms - m * 60000) / 1000).toFixed(1).padStart(4, "0") + "s";
  };
  const fmtTok = (n) => n < 1000 ? String(n) : n < 10000 ? (n / 1000).toFixed(1) + "k" : n < 1e6 ? Math.round(n / 1000) + "k" : (n / 1e6).toFixed(1) + "M";
  const fmtCost = (c) => c === null || c === undefined ? "—" : c === 0 ? "$0" : c < 0.01 ? "$" + c.toFixed(4) : "$" + c.toFixed(2);

  // ---- links ---------------------------------------------------------------------------
  function openLink(url) {
    if (!/^https:\/\/[^\s"'<>]+$/.test(url || "")) return;
    if (window.parent !== window) {
      window.parent.postMessage({ type: "uml-mcp/open-link", url: url }, "*");
      if (UmlInteract.bridged) return;
    }
    window.open(url, "_blank", "noopener,noreferrer");
  }

  // ---- folding and hiding: the helper owns the state, the rows close their gaps --------
  // A step with children is a helper group (its caret carries data-ix-group); folding it
  // hides every row inside. Hidden kinds come from the legend and the Show menu.
  const gone = (id) => document.querySelector("#waterfall g.row[data-id=\"" + esc(id) + "\"]")?.classList.contains("ix-hidden");
  function reflow(svg) {
    const top = +svg.dataset.rowTop, h = +svg.dataset.row, gap = +svg.dataset.legendGap;
    let i = 0;
    rowsOf(svg).forEach((g) => {
      const id = g.dataset.id, hide = g.classList.contains("ix-hidden");
      g.classList.toggle("gone", hide);
      g.classList.toggle("folded", folded.has(id));
      if (steps.get(id).children.length) g.setAttribute("aria-expanded", String(!folded.has(id)));
      if (hide) return;
      g.setAttribute("transform", "translate(0," + (top + i * h) + ")");
      const bg = g.querySelector(".rowbg");
      if (bg) bg.classList.toggle("stripe", i % 2 === 1);
      i += 1;
    });
    const end = top + i * h, H = end + gap + 34, W = svg.viewBox.baseVal.width;
    svg.querySelectorAll(".gridline, .lifeline").forEach((l) => l.setAttribute("y2", String(end)));
    const legend = svg.querySelector(".legend");
    if (legend) legend.setAttribute("transform", "translate(0," + (end + gap) + ")");
    svg.setAttribute("viewBox", "0 0 " + W + " " + H);
    svg.setAttribute("height", String(H));
    svg.querySelector("rect.bg").setAttribute("height", String(H));
  }
  function changed(state) {
    folded = new Set(state.collapsed);
    Object.values(views).forEach(reflow);
    if (selected && gone(selected)) closeCard();
    syncCollapseButton();
    if (ix && ix.fitted) ix.fit();
  }
  function setCollapsed(id, fold) {
    const s = steps.get(id);
    if (s && s.children.length && ix) ix.setCollapsed(id, fold);
  }
  function reveal(id) {
    for (let p = steps.get(id).parent; p; p = steps.get(p).parent) if (folded.has(p)) ix.setCollapsed(p, false);
    if (gone(id)) ix.setCat(steps.get(id).kind, true);
    for (let p = steps.get(id).parent; p; p = steps.get(p).parent) if (gone(p)) ix.setCat(steps.get(p).kind, true);
  }
  const foldable = data.steps.filter((s) => s.kind === "subagent" && s.children.length && s.parent);
  const foldTargets = foldable.length ? foldable : data.steps.filter((s) => s.kind === "subagent" && s.children.length);
  const collapseBtn = $("collapse");
  function syncCollapseButton() {
    const all = foldTargets.length > 0 && foldTargets.every((s) => folded.has(s.id));
    collapseBtn.textContent = all ? "Expand" : "Collapse";
    collapseBtn.setAttribute("aria-pressed", String(all));
  }
  collapseBtn.disabled = !foldTargets.length;
  collapseBtn.addEventListener("click", () => {
    const fold = !foldTargets.every((s) => folded.has(s.id));
    foldTargets.forEach((s) => ix.setCollapsed(s.id, fold));
  });

  // ---- detail card -------------------------------------------------------------------
  const card = $("card"), docsBtn = $("c-docs");
  let docsUrl = null;
  docsBtn.addEventListener("click", () => openLink(docsUrl));
  $("c-close").addEventListener("click", () => closeCard());
  function markSelected() {
    Object.values(views).forEach((svg) => rowsOf(svg).forEach((g) => g.classList.toggle("sel", g.dataset.id === selected)));
  }
  function closeCard() { selected = null; card.hidden = true; markSelected(); }
  const PREVIEW = 280;
  function textBlock(label, text) {
    const box = el("section", null, "blk"), pre = el("pre");
    box.append(el("h3", label), pre);
    const long = text.length > PREVIEW;
    const short = text.slice(0, PREVIEW).trimEnd() + "…";
    pre.textContent = long ? short : text;
    if (long) {
      const more = el("button", "Show all (" + text.length + " characters)", "more");
      more.type = "button";
      more.setAttribute("aria-expanded", "false");
      more.addEventListener("click", () => {
        const open = more.getAttribute("aria-expanded") !== "true";
        pre.textContent = open ? text : short;
        more.textContent = open ? "Show less" : "Show all (" + text.length + " characters)";
        more.setAttribute("aria-expanded", String(open));
      });
      box.append(more);
    }
    return box;
  }
  function stat(label, value, cls) { const d = el("div", label, cls); d.append(el("b", value)); return d; }
  function select(id) {
    const s = steps.get(id);
    if (!s) return;
    selected = id;
    markSelected();
    $("c-kind").textContent = s.kindLabel + (critical.has(id) ? " · critical path" : "");
    $("c-title").textContent = s.name;
    const sub = [s.model, s.tool && s.tool !== s.name ? s.tool : "", fmtMs(s.end - s.start)].filter(Boolean);
    $("c-sub").textContent = sub.join(" · ");
    $("c-dot").style.background = s.color;
    docsUrl = s.docs_url;
    docsBtn.hidden = !docsUrl;
    docsBtn.textContent = "Open documentation ↗";
    if (docsUrl) docsBtn.title = docsUrl;
    const body = $("c-body");
    body.replaceChildren();
    const grid = el("div", null, "stats");
    grid.append(stat("Start", fmtMs(s.start - data.start)), stat("Duration", fmtMs(s.end - s.start)),
      stat("Status", s.status, s.status === "error" ? "bad" : s.status === "retry" ? "warn" : ""));
    if (s.tokens) grid.append(stat("Tokens in", fmtTok(s.tokens.in)), stat("Tokens out", fmtTok(s.tokens.out)), stat("Cached", fmtTok(s.tokens.cached)));
    if (s.cost_usd !== null && s.cost_usd !== undefined) grid.append(stat("Cost", fmtCost(s.cost_usd)));
    body.append(grid);
    if (s.note) { const n = el("section", null, "blk"); n.append(el("h3", "Note"), el("p", s.note)); body.append(n); }
    if (s.input) body.append(textBlock("Input", s.input));
    if (s.output) body.append(textBlock("Output", s.output));
    if (s.docs.length) {
      const box = el("section", null, "blk");
      box.append(el("h3", "Retrieved documents · " + s.docs.length));
      s.docs.forEach((d) => {
        const row = el("div", null, "doc");
        row.append(el("span", d.title, "dt"), el("span", d.score === null ? "" : d.score.toFixed(2), "score"));
        if (d.score !== null) {
          const meter = el("div", null, "meter"), bar = el("span");
          bar.style.width = Math.max(0, Math.min(1, d.score)) * 100 + "%";
          meter.append(bar);
          row.append(meter);
        }
        if (d.source) {
          const src = el("div", null, "ds");
          if (/^https:\/\//.test(d.source)) {
            const b = el("button", d.source.replace(/^https:\/\//, "") + " ↗");
            b.type = "button";
            b.addEventListener("click", () => openLink(d.source));
            src.append(b);
          } else src.textContent = d.source;
          row.append(src);
        }
        box.append(row);
      });
      body.append(box);
    }
    const related = [];
    if (s.parent) related.push(["Parent", [s.parent]]);
    if (s.children.length) related.push(["Steps inside · " + s.children.length, s.children]);
    related.forEach(([label, ids]) => {
      const box = el("section", null, "blk"), links = el("div", null, "links");
      box.append(el("h3", label), links);
      ids.forEach((cid) => {
        const b = el("button", steps.get(cid).name);
        b.type = "button";
        b.addEventListener("click", () => { reveal(cid); select(cid); });
        links.append(b);
      });
      body.append(box);
    });
    card.hidden = false;
    card.scrollTop = 0;
    $("status").textContent = "Selected " + s.kindLabel + ": " + s.name;
  }

  // ---- hover: a step lights up its parent, the steps inside it and its fold caret -------
  function related(el) {
    const row = el.closest("g.row, g.msg");
    const id = el.getAttribute("data-ix-node") || el.getAttribute("data-ix-group");
    const s = steps.get(id);
    if (!s) return;
    const ids = [s.parent, ...s.children].filter(Boolean);
    ids.forEach((rid) => document.querySelectorAll("[data-ix-node=\"" + esc(rid) + "\"]").forEach((n) => n.classList.add("ix-rel")));
    if (row) row.classList.add("ix-rel");
    main.querySelectorAll("g.row.ix-rel [data-ix-group], g.msg.ix-rel [data-ix-group]").forEach((n) => n.classList.add("ix-rel"));
  }

  // ---- pointer and keys --------------------------------------------------------------
  main.addEventListener("click", (e) => {
    if (card.contains(e.target)) return;
    const t = e.target.closest ? e.target : null;
    const caret = t && t.closest(".caret"), row = t && t.closest("g.row, g.msg");
    if (caret && row) { setCollapsed(row.dataset.id, !folded.has(row.dataset.id)); return; }
    if (row) select(row.dataset.id); else closeCard();
  });
  document.addEventListener("keydown", (e) => {
    const row = e.target.closest && e.target.closest("g.row, g.msg");
    if (!row) return;
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); select(row.dataset.id); }
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); setCollapsed(row.dataset.id, e.key === "ArrowLeft"); }
  });

  // ---- toolbar -----------------------------------------------------------------------
  function showView(next) {
    view = next === "flow" ? "flow" : "waterfall";
    Object.entries(views).forEach(([name, svg]) => svg.toggleAttribute("hidden", name !== view));
    $("v-waterfall").setAttribute("aria-pressed", String(view === "waterfall"));
    $("v-flow").setAttribute("aria-pressed", String(view === "flow"));
  }
  function setView(next) {
    showView(next);
    if (ix) { ix.refresh(); ix.fit(); }
  }
  $("v-waterfall").addEventListener("click", () => setView("waterfall"));
  $("v-flow").addEventListener("click", () => setView("flow"));
  Object.values(views).forEach((svg) => rowsOf(svg).forEach((g) => g.classList.toggle("crit", critical.has(g.dataset.id))));
  const critBtn = $("crit");
  function setCrit(on) {
    stage.classList.toggle("crit-on", on);
    critBtn.setAttribute("aria-pressed", String(on));
  }
  critBtn.addEventListener("click", () => {
    const on = !stage.classList.contains("crit-on");
    setCrit(on);
    $("status").textContent = on ? "Critical path: " + data.critical.map((id) => steps.get(id).name).join(" → ") : "Critical path hidden";
  });
  const themeBtn = $("theme");
  const labelTheme = () => { themeBtn.textContent = root.dataset.theme === "dark" ? "Light" : "Dark"; };
  themeBtn.addEventListener("click", () => { root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark"; labelTheme(); });

  // ---- exports: the visible view with a concrete stylesheet (no CSS variables) ---------
  function svgText(opts) {
    opts = opts || {};
    const clone = views[view].cloneNode(true);
    clone.removeAttribute("hidden");
    clone.removeAttribute("id");
    clone.querySelectorAll(".gone, .ix-hidden, .ix-ui").forEach((n) => n.remove());
    [clone, ...clone.querySelectorAll("*")].forEach((n) => {
      [...n.attributes].forEach((a) => { if (/^(data-ix-|tabindex$|role$|aria-(expanded|pressed)$|style$)/.test(a.name)) n.removeAttribute(a.name); });
      n.classList.remove("sel", "ix-rel", "ix-hover", "ix-hovering", "ix-legend-item", "ix-collapsed");
    });
    views[view].querySelectorAll(".legend .lg[aria-pressed=false]").forEach((lg) => {
      const copy = clone.querySelector(".legend .lg[data-kind=\"" + esc(lg.dataset.kind) + "\"]");
      if (copy) copy.setAttribute("opacity", "0.35");
    });
    const style = document.createElementNS(SVGNS, "style");
    style.textContent = exportCss[root.dataset.theme === "light" ? "light" : "dark"];
    clone.insertBefore(style, clone.querySelector("rect.bg"));
    if (opts.view) {
      const v = opts.view.map((n) => +(+n).toFixed(2));
      clone.setAttribute("viewBox", v.join(" "));
      clone.setAttribute("width", String(Math.round(opts.width)));
      clone.setAttribute("height", String(Math.round(opts.height)));
      const bg = document.createElementNS(SVGNS, "rect");
      [["x", v[0]], ["y", v[1]], ["width", v[2]], ["height", v[3]], ["fill", opts.background]].forEach(([k, val]) => bg.setAttribute(k, String(val)));
      clone.insertBefore(bg, clone.querySelector("rect.bg"));
    }
    return new XMLSerializer().serializeToString(clone);
  }

  // ---- go ----------------------------------------------------------------------------
  const saved = UmlInteract.saved;
  if (saved && saved.extra) showView(saved.extra.view);
  if (!(saved && saved.theme) && root.dataset.auto === "1" && window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches) root.dataset.theme = "light";
  const kinds = [];
  data.steps.forEach((s) => { if (!kinds.some((c) => c.key === s.kind)) kinds.push({ key: s.kind, label: s.kindLabel, color: s.color }); });
  ix = UmlInteract.create({
    main: main,
    stage: stage,
    toolbar: document.querySelector("header .toolbar"),
    name: data.title || "agent-trace",
    content: () => views[view],
    // A long trace fits its width and is read by dragging down, as before.
    size: () => {
      const vb = views[view].viewBox.baseVal, r = main.getBoundingClientRect();
      const w = Math.max(120, r.width - 32), h = Math.max(120, r.height - 32), kw = w / vb.width;
      return h / vb.height < kw * 0.6 ? [vb.width, Math.min(vb.height, h / kw)] : [vb.width, vb.height];
    },
    maxFit: 1.5,
    cats: kinds,
    catsTitle: "Step kinds",
    groupsTitle: "Fold",
    folds: false,
    onChange: changed,
    onHover: related,
    onEscape: () => closeCard(),
    svgText: () => svgText(),
    viewSvgText: (v, bg) => svgText({ view: v.region, width: v.width, height: v.height, background: bg }),
    save: () => ({ view: view, crit: stage.classList.contains("crit-on") }),
    restore: (extra) => { if (extra) setCrit(!!extra.crit); },
  });
  Object.values(views).forEach((svg) => svg.querySelectorAll(".legend .lg[data-kind]").forEach((lg) => ix.bindLegend(lg, lg.dataset.kind)));
  ix.apply();
  labelTheme();
  document.body.dataset.ready = "1";
  window.__trace = {
    select, setView, fit: () => ix.fit(), close: closeCard,
    collapse: (id) => setCollapsed(id, true), expand: (id) => setCollapsed(id, false),
    get selected() { return selected; }, get view() { return view; }, get zoom() { return ix.scale; },
  };
})();
