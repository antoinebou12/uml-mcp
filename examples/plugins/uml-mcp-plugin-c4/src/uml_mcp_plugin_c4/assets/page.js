/* The C4 drill-down page. Every view is already drawn (one <svg class="view"> each); this
 * script switches between them with a short zoom transition and fills the detail card (text
 * only, never markup). The shared helper (UmlInteract, inlined above this script) gives the
 * toolbar's zoom, Fit, Reset, Show, Screenshot and Export controls, hover and the viewer
 * bridge; this script drives it with the visible drawing's viewBox and its SVG export. */
(function () {
  'use strict';
  var root = document.documentElement;
  var data = JSON.parse(document.getElementById('model').textContent);
  var main = document.querySelector('main');
  var card = document.getElementById('details');
  var crumbs = document.getElementById('crumbs');
  var status = document.getElementById('status');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var embedded = window.self !== window.top;
  if (embedded) root.setAttribute('data-embedded', '1');
  if (root.dataset.auto === '1') {
    var dark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
    root.className = dark ? 'dark' : 'light';
  }

  // every view is drawn flowing top-down (TB) and, unless the source fixed one, left-right
  // (LR); the page shows whichever is larger once fitted into the frame
  var layouts = {};
  document.querySelectorAll('svg.view').forEach(function (svg) {
    (layouts[svg.dataset.view] = layouts[svg.dataset.view] || {})[svg.dataset.dir] = svg;
    var vb = svg.viewBox.baseVal;
    svg._full = [vb.x, vb.y, vb.width, vb.height];
  });
  var current = null, selected = null;
  function bestDir(key) {
    var r = main.getBoundingClientRect(), best = null, scale = -1;
    Object.keys(layouts[key]).forEach(function (d) {
      var f = layouts[key][d]._full, s = Math.min(r.width / f[2], r.height / f[3]);
      if (s > scale * 1.04) { scale = s; best = d; }
    });
    return best;
  }
  // finish any transition: only the current drawing stays on screen
  function settle() {
    document.querySelectorAll('svg.view.on').forEach(function (svg) {
      if (svg.getAnimations) svg.getAnimations().forEach(function (a) { a.cancel(); });
      if (!current || svg !== cur()) svg.classList.remove('on');
    });
  }
  function svgFor(key) { return layouts[key] && layouts[key][bestDir(key)]; }
  function cur() { return layouts[current][cur.dir]; }

  // ------------------------------------------------------------------ pan and zoom
  // The shared helper (UmlInteract) owns pan, zoom, fit and the keys; it hands each change
  // to place(), which turns it into the visible drawing's viewBox.
  var ix = null, lastK = 1;
  function setBox(svg, box) { svg._box = box; svg.setAttribute('viewBox', box.map(function (v) { return v.toFixed(1); }).join(' ')); }
  function place(k, x, y) {
    var svg = cur(), f = svg._full, r = main.getBoundingClientRect();
    setBox(svg, [f[0] - x / k, f[1] - y / k, Math.max(1, r.width) / k, Math.max(1, r.height) / k]);
    lastK = k;
    sizeFolds();
  }
  // the boundary's collapse button is drawn in diagram units: keep it a usable size on
  // screen when a large view is zoomed out, pinned to the frame's top-right corner
  function sizeFolds() {
    var s = Math.min(3, Math.max(1, 1 / lastK));
    cur().querySelectorAll('.boundary > .ix-fold').forEach(function (f) {
      var frame = f.parentNode.querySelector('.frame');
      var right = +frame.getAttribute('x') + +frame.getAttribute('width'), top = +frame.getAttribute('y');
      f.setAttribute('transform', 'translate(' + (right - 30 * s) + ',' + (top + 6 * s) + ') scale(' + s + ')');
    });
  }
  function fit() { if (ix) ix.fit(); }
  // Only the drawing on screen carries live data-ix-* markup for the helper; the other
  // drawings keep theirs parked as data-ixp-* so hide, collapse and hover see one view.
  function mark(svg, live) {
    var from = live ? 'data-ixp-' : 'data-ix-', to = live ? 'data-ix-' : 'data-ixp-';
    svg.querySelectorAll('*').forEach(function (n) {
      Array.from(n.attributes).forEach(function (a) {
        if (a.name.indexOf(from) !== 0) return;
        n.setAttribute(to + a.name.slice(from.length), a.value);
        n.removeAttribute(a.name);
      });
    });
  }
  document.querySelectorAll('svg.view').forEach(function (svg) { mark(svg, false); });
  /* Show ``svg`` as the current drawing: fitted, with the helper's markup and folds. */
  function show(svg, old) {
    if (old && old !== svg) mark(old, false);
    mark(svg, true);
    svg.classList.add('on');
    if (ix) { ix.clearHover(); ix.fit(); ix.refresh(); sizeFolds(); }
  }

  // ------------------------------------------------------------------ views
  function el(tag, text, cls) {
    var n = document.createElement(tag);
    if (text !== undefined && text !== null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  }
  function renderCrumbs() {
    crumbs.textContent = '';
    var list = data.views[current].crumbs;
    list.forEach(function (c, i) {
      if (i) crumbs.appendChild(el('span', '›', 'sep'));
      var b = el('button', c[1]); b.type = 'button';
      if (i === list.length - 1) b.setAttribute('aria-current', 'page');
      else b.addEventListener('click', function () { go(c[0]); });
      crumbs.appendChild(b);
    });
    document.getElementById('up').disabled = list.length < 2;
  }
  function centreOf(svg, id) {
    var g = id && svg.querySelector('[data-id="' + CSS.escape(id) + '"]');
    var r = g ? g.getBoundingClientRect() : main.getBoundingClientRect();
    var m = main.getBoundingClientRect();
    return (r.left + r.width / 2 - m.left) + 'px ' + (r.top + r.height / 2 - m.top) + 'px';
  }
  /* Switch to view ``key``. Going down zooms into the box that was opened; going up zooms
   * out of it, so the reader always sees where they are. */
  function go(key, opts) {
    opts = opts || {};
    if (!layouts[key]) return false;
    settle();
    var prev = current, oldSvg = prev && cur(), newSvg = svgFor(key);
    if (key === prev) { if (opts.select) select(opts.select); return true; }
    var down = prev && data.views[key].crumbs.length > data.views[prev].crumbs.length;
    var pivot = down ? data.views[key].focus : (prev ? data.views[prev].focus : null);
    clearSelection();
    hideCard();
    current = key;
    cur.dir = newSvg.dataset.dir;
    show(newSvg, oldSvg);
    if (oldSvg && !reduce && newSvg.animate) {
      var origin = down ? centreOf(oldSvg, pivot) : centreOf(newSvg, pivot);
      oldSvg.style.transformOrigin = origin; newSvg.style.transformOrigin = origin;
      var t = { duration: 380, easing: 'cubic-bezier(.2,.7,.2,1)' };
      oldSvg.animate(down ? [{ transform: 'scale(1)', opacity: 1 }, { transform: 'scale(2.2)', opacity: 0 }]
        : [{ transform: 'scale(1)', opacity: 1 }, { transform: 'scale(.45)', opacity: 0 }], t)
        .onfinish = function () { if (current !== prev) oldSvg.classList.remove('on'); };
      newSvg.animate(down ? [{ transform: 'scale(.45)', opacity: 0 }, { transform: 'scale(1)', opacity: 1 }]
        : [{ transform: 'scale(2.2)', opacity: 0 }, { transform: 'scale(1)', opacity: 1 }], t);
    } else if (oldSvg) {
      oldSvg.classList.remove('on');
    }
    renderCrumbs();
    status.textContent = data.views[key].title;
    if (opts.select) select(opts.select);
    else if (!down && pivot && prev) select(pivot, { quiet: true });
    return true;
  }
  function up() {
    var list = data.views[current].crumbs;
    if (list.length > 1) go(list[list.length - 2][0]);
  }

  // ------------------------------------------------------------------ selection and card
  function clearSelection() {
    selected = null;
    if (!current) return;
    cur().querySelectorAll('.sel,.dim,.on').forEach(function (n) {
      if (n.classList.contains('view')) return;
      n.classList.remove('sel', 'dim', 'on');
    });
  }
  function hideCard() { card.hidden = true; }
  function nameOf(id) { return (data.elements[id] || {}).name || id; }
  function relText(r) { return [r.label, r.technology ? '[' + r.technology + ']' : ''].filter(Boolean).join(' '); }
  function within(id, ancestor) {
    for (var c = id; c; c = (data.elements[c] || {}).parent) if (c === ancestor) return true;
    return false;
  }
  /* Highlight ``id`` and its lines in the current view; ``quiet`` skips the card. */
  function select(id, opts) {
    opts = opts || {};
    var svg = cur();
    clearSelection();
    var target = svg.querySelector('.el[data-id="' + CSS.escape(id) + '"], .boundary[data-id="' + CSS.escape(id) + '"]');
    if (!target) return false;
    selected = id;
    target.classList.add('sel');
    var keep = new Set([id]);
    svg.querySelectorAll('.rel').forEach(function (r) {
      var hit = r.dataset.from === id || r.dataset.to === id;
      r.classList.toggle('on', hit);
      if (hit) { keep.add(r.dataset.from); keep.add(r.dataset.to); }
    });
    if (!target.classList.contains('boundary')) {
      svg.querySelectorAll('.el').forEach(function (n) { n.classList.toggle('dim', !keep.has(n.dataset.id)); });
      svg.querySelectorAll('.rel').forEach(function (r) { r.classList.toggle('dim', !r.classList.contains('on')); });
    }
    if (!opts.quiet) showElement(id);
    return true;
  }
  function openCard(kind, title, sub) {
    card.textContent = '';
    var close = el('button', '×', 'close'); close.type = 'button'; close.setAttribute('aria-label', 'Close');
    close.addEventListener('click', function () { hideCard(); clearSelection(); });
    card.append(close, el('div', kind, 'kind'), el('h2', title));
    if (sub) card.appendChild(el('p', sub, 'sub'));
    card.hidden = false;
  }
  function linkList(heading, items) {
    if (!items.length) return;
    card.appendChild(el('div', heading + ' · ' + items.length, 'h'));
    var box = el('div', null, 'links');
    items.forEach(function (item) {
      var b = el('button', item.label); b.type = 'button';
      if (item.via) b.appendChild(el('span', '  ' + item.via, 'via'));
      b.addEventListener('click', function (e) { e.stopPropagation(); reveal(item.id); });
      box.appendChild(b);
    });
    card.appendChild(box);
  }
  function showElement(id) {
    var item = data.elements[id];
    openCard(item.kicker, item.name, item.type);
    if (item.description) card.appendChild(el('p', item.description));
    var actions = el('div', null, 'actions');
    if (item.drill && item.drill !== current) {
      var open = el('button', item.level === 'system' ? 'Open containers ⤵' : 'Open components ⤵', 'primary');
      open.type = 'button'; open.addEventListener('click', function () { go(item.drill); });
      actions.appendChild(open);
    }
    if (item.docs) {
      var docs = el('button', 'Open documentation ↗'); docs.type = 'button'; docs.id = 'd-docs';
      docs.addEventListener('click', function () { openLink(item.docs); });
      actions.appendChild(docs);
    }
    if (actions.childNodes.length) card.appendChild(actions);
    var out = [], inn = [];
    data.relations.forEach(function (r) {
      var from = within(r.from, id), to = within(r.to, id);
      if (from && !to) out.push({ id: r.to, label: '→ ' + nameOf(r.to), via: relText(r) });
      else if (to && !from) inn.push({ id: r.from, label: '← ' + nameOf(r.from), via: relText(r) });
    });
    linkList('Uses', out);
    linkList('Used by', inn);
  }
  function showEdge(edgeId) {
    var e = data.views[current].edges[edgeId];
    if (!e) return;
    clearSelection();
    var svg = cur();
    svg.querySelectorAll('.rel').forEach(function (r) {
      r.classList.toggle('on', r.dataset.id === edgeId);
      r.classList.toggle('dim', r.dataset.id !== edgeId);
    });
    svg.querySelectorAll('.el').forEach(function (n) { n.classList.toggle('dim', n.dataset.id !== e.from && n.dataset.id !== e.to); });
    openCard('Relationship' + (e.members.length > 1 ? ' · ' + e.members.length + ' merged' : ''), nameOf(e.from) + ' → ' + nameOf(e.to));
    linkList('Underlying relations', e.members.map(function (i) {
      var r = data.relations[i];
      return { id: r.to, label: nameOf(r.from) + ' → ' + nameOf(r.to), via: relText(r) };
    }));
  }
  /* Show an element wherever it is drawn as a box, switching views when needed. */
  function reveal(id) {
    var item = data.elements[id];
    if (!item) return;
    if (cur().querySelector('.el[data-id="' + CSS.escape(id) + '"]')) { select(id); return; }
    go(item.home, { select: id });
  }

  function openLink(url) {
    if (!/^https:\/\/[^\s"'<>]+$/.test(url || '')) return;
    if (embedded) {
      window.parent.postMessage({ type: 'uml-mcp/open-link', url: url }, '*');
      if (UmlInteract.bridged) return;
    }
    window.open(url, '_blank', 'noopener,noreferrer');
  }

  // ------------------------------------------------------------------ clicks and keys
  function activate(target, e) {
    var g = target.closest && target.closest('.el, .boundary, .rel');
    if (!g || !cur().contains(g)) { hideCard(); clearSelection(); return; }
    if (g.classList.contains('rel')) { showEdge(g.dataset.id); return; }
    var id = g.dataset.id;
    if (g.classList.contains('el') && g.dataset.drill && !(e && (e.shiftKey || e.altKey))) { go(g.dataset.drill); return; }
    select(id);
  }
  // the helper swallows the click that ends a drag, so a pan never opens a box
  main.addEventListener('click', function (e) {
    if (card.contains(e.target)) return;
    activate(e.target, e);
  });
  document.addEventListener('keydown', function (e) {
    var t = e.target;
    if ((e.key === 'Enter' || e.key === ' ') && t.closest && t.closest('svg.view')) { e.preventDefault(); activate(t, e); return; }
    if (t.tagName === 'BUTTON' || t.tagName === 'SUMMARY') return;
    // + - 0 belong to the helper; Esc closes an open menu there before it goes up a level
    if ((e.key === 'Escape' || e.key === 'Backspace') && !document.querySelector('details.ix-menu[open]')) {
      if (!card.hidden) { hideCard(); clearSelection(); } else up();
    }
  });

  // ------------------------------------------------------------------ toolbar
  function on(id, fn) { document.getElementById(id).addEventListener('click', fn); }
  on('up', up);
  on('theme', function () { root.className = root.className === 'dark' ? 'light' : 'dark'; });

  // ------------------------------------------------------------------ export
  /* The drawing on screen as a standalone SVG with its theme's stylesheet: hidden items,
   * page affordances and the helper's controls are left out. ``opts.view`` crops it. */
  function svgText(opts) {
    opts = opts || {};
    if (ix) ix.clearHover();
    var theme = root.className === 'dark' ? 'dark' : 'light';
    var clone = cur().cloneNode(true);
    clone.querySelectorAll('.badge, .hit, .ix-hidden, .ix-ui').forEach(function (n) { n.remove(); });
    clone.querySelectorAll('.key[aria-pressed="false"]').forEach(function (n) { n.setAttribute('opacity', '0.4'); });
    clone.querySelectorAll('*').forEach(function (n) {
      n.classList.remove('sel', 'dim', 'on', 'ix-hover', 'ix-rel', 'ix-hovering', 'ix-collapsed', 'ix-legend-item');
      Array.from(n.attributes).forEach(function (a) {
        if (/^(data-ix|tabindex$|role$|aria-pressed$)/.test(a.name)) n.removeAttribute(a.name);
      });
    });
    var full = cur()._full, view = opts.view || full;
    clone.setAttribute('viewBox', view.map(function (v) { return +(+v).toFixed(2); }).join(' '));
    clone.setAttribute('width', Math.round(opts.width || view[2]));
    clone.setAttribute('height', Math.round(opts.height || view[3]));
    clone.setAttribute('class', 'c4 ' + theme);
    clone.removeAttribute('style');
    clone.removeAttribute('data-dir');
    if (opts.view) {
      var bg = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
      [['x', view[0]], ['y', view[1]], ['width', view[2]], ['height', view[3]], ['fill', data.background[theme]]]
        .forEach(function (p) { bg.setAttribute(p[0], p[1]); });
      clone.insertBefore(bg, clone.firstChild);
    }
    var style = document.createElementNS('http://www.w3.org/2000/svg', 'style');
    style.textContent = data.css[theme];
    clone.insertBefore(style, clone.firstChild);
    return new XMLSerializer().serializeToString(clone);
  }

  // the viewBox keeps a drawing fitted; a frame that turns from portrait to landscape (or
  // back) swaps in the other flow when it shows the view larger
  window.addEventListener('resize', function () {
    if (!current) return;
    var next = bestDir(current);
    if (next === cur.dir) {
      if (!ix.fitted) ix.setView(ix.view());  // keep the zoom, match the new frame
      return;
    }
    var keep = selected, old = cur();
    cur.dir = next;
    settle();
    show(cur(), old);
    if (keep) select(keep, { quiet: card.hidden });
  });

  // a page saved with Export > HTML reopens on the level, theme and view it was saved with
  var saved = (UmlInteract.saved || {}).extra || {};
  if (saved.theme === 'light' || saved.theme === 'dark') root.className = saved.theme;
  go(layouts[saved.view] ? saved.view : data.start);
  ix = UmlInteract.create({
    main: main,
    toolbar: document.querySelector('header .bar'),
    content: cur,
    size: function () { var f = cur()._full; return [f[2], f[3]]; },
    transform: place,
    name: data.title,
    cats: data.cats,
    catsTitle: 'Legend',
    groupsTitle: 'Boundaries',
    noPan: '#details',
    maxFit: 3,
    svgText: function () { return svgText(); },
    viewSvgText: function (v) {
      var f = cur()._full, r = v.region;
      return svgText({ view: [f[0] + r[0], f[1] + r[1], r[2], r[3]], width: v.width, height: v.height });
    },
    save: function () { return { view: current, theme: root.className }; },
    onReset: function () { hideCard(); clearSelection(); },
  });
  sizeFolds();
  document.querySelectorAll('svg.view .legend .key').forEach(function (k) { ix.bindLegend(k, k.dataset.key); });
  if (data.select && !saved.view) select(data.select, { quiet: true });
  window.__c4 = {
    go: go, up: up, select: select, reveal: reveal, fit: fit, svgText: svgText,
    get view() { return current; },
    get direction() { return cur.dir; },
    get selected() { return selected; },
    box: function () { return (cur()._box || cur()._full).slice(); },
  };
})();
