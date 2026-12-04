/* uml-mcp shared interactivity for interactive diagram pages.
 *
 * Inlined at the top of a page's single <script>, so the page's Content-Security-Policy
 * hash covers it. It gives every page the same controls:
 *   - pan and zoom: drag, wheel, pinch, + - 0 keys, zoom buttons, Fit and Reset;
 *   - hide and collapse: legend toggles per category, collapsible groups, Show all;
 *   - hover: connected items light up, a small tooltip shows details;
 *   - Screenshot (PNG of the current view) and Export (SVG, PNG, interactive HTML);
 *   - the MCP App viewer bridge (uml-mcp/plugin-ready, plugin-export, plugin-download).
 *
 * The page marks up its drawing with data attributes; the helper reads them:
 *   data-ix-node="id"        a node                (optional data-ix-cat, data-ix-in)
 *   data-ix-from / data-ix-to an edge or edge label (optional data-ix-cat)
 *   data-ix-group="id"       a collapsible group   (optional data-ix-in: parent group ids)
 *   data-ix-in="g1 g2"       groups the item sits in (parents are followed automatically)
 *   data-ix-cat="key"        legend category; data-ix-label / data-ix-info feed the tooltip
 */
var UmlInteract = (function () {
  'use strict';
  var doc = document, root = doc.documentElement;
  var SVGNS = 'http://www.w3.org/2000/svg';
  var XHTMLNS = root.namespaceURI;
  // The page as served, captured before any page code changes the DOM. The HTML export is
  // this markup plus the reader's saved state, so it reopens fully interactive and offline.
  var ORIGINAL = '<!doctype html>\n' + root.outerHTML;
  var STATE_ID = 'ix-state';
  var saved = null;
  try {
    var stateEl = doc.getElementById(STATE_ID);
    if (stateEl) saved = JSON.parse(stateEl.textContent);
  } catch (err) { saved = null; }
  var framed = window.parent !== window, bridged = false, current = null;

  // ------------------------------------------------------------------ small helpers
  function make(tag, cls, text) {
    var e = doc.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function svgEl(tag, attrs) {
    var e = doc.createElementNS(SVGNS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    return e;
  }
  function words(value) { return String(value || '').split(/\s+/).filter(Boolean); }
  function fileName(name, ext) {
    var base = String(name || 'diagram').replace(/[^A-Za-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '');
    return (base || 'diagram') + '.' + ext;
  }
  function editable(t) {
    return !!(t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)));
  }

  // ------------------------------------------------------------------ downloads + bridge
  function download(content, mime, filename) {
    var blob = content instanceof Blob ? content : new Blob([content], { type: mime });
    if (bridged) {
      var reader = new FileReader();
      reader.onload = function () {
        window.parent.postMessage({ type: 'uml-mcp/plugin-download', filename: filename,
          mime_type: mime, blob: String(reader.result).split(',')[1] }, '*');
      };
      reader.readAsDataURL(blob);
      return;
    }
    var a = doc.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    doc.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1500);
  }
  if (framed) {
    window.addEventListener('message', function (event) {
      if (event.source !== window.parent || !event.data) return;
      if (event.data.type === 'uml-mcp/plugin-bridge-ready') { bridged = true; return; }
      if (event.data.type === 'uml-mcp/plugin-export' && current) current.exportAs(event.data.format);
    });
  }

  // ------------------------------------------------------------------ SVG serialisation
  // Computed styles are copied onto the clone, so CSS variables, themes and hidden state
  // survive into a standalone file that has none of the page's stylesheets.
  var INHERITED = ['fill', 'fill-opacity', 'fill-rule', 'stroke', 'stroke-width', 'stroke-opacity',
    'stroke-dasharray', 'stroke-dashoffset', 'stroke-linecap', 'stroke-linejoin', 'font-family',
    'font-size', 'font-weight', 'font-style', 'text-anchor', 'dominant-baseline', 'letter-spacing',
    'paint-order', 'visibility', 'color'];
  var OWN = { opacity: '1', filter: 'none', 'alignment-baseline': 'auto', 'text-decoration-line': 'none' };
  function inlineStyles(src, clone) {
    var from = [src].concat(Array.from(src.querySelectorAll('*')));
    var to = [clone].concat(Array.from(clone.querySelectorAll('*')));
    var parentStyle = new Map(), drop = [];
    from.forEach(function (node, i) {
      var copy = to[i];
      if (!copy || !copy.style) return;
      var cs = getComputedStyle(node);
      if (cs.display === 'none' || (node.classList && node.classList.contains('ix-ui'))) { drop.push(copy); return; }
      var up = node.parentNode && parentStyle.get(node.parentNode);
      INHERITED.forEach(function (p) {
        var v = cs.getPropertyValue(p);
        if (v && (!up || up.getPropertyValue(p) !== v || node === src)) copy.style.setProperty(p, v);
      });
      Object.keys(OWN).forEach(function (p) {
        var v = cs.getPropertyValue(p);
        if (v && v !== OWN[p]) copy.style.setProperty(p, v);
      });
      if (copy.classList) copy.classList.remove('ix-hover', 'ix-rel', 'ix-hovering');
      parentStyle.set(node, cs);
    });
    drop.forEach(function (n) { if (n !== clone) n.remove(); });
  }
  function svgText(svg, opts) {
    opts = opts || {};
    var clone = svg.cloneNode(true);
    inlineStyles(svg, clone);
    var vb = svg.viewBox && svg.viewBox.baseVal && svg.viewBox.baseVal.width ?
      [svg.viewBox.baseVal.x, svg.viewBox.baseVal.y, svg.viewBox.baseVal.width, svg.viewBox.baseVal.height] :
      [0, 0, svg.clientWidth || 800, svg.clientHeight || 600];
    var view = opts.view || vb;
    clone.setAttribute('xmlns', SVGNS);
    clone.setAttribute('viewBox', view.map(function (n) { return +(+n).toFixed(2); }).join(' '));
    clone.setAttribute('width', Math.round(opts.width || view[2]));
    clone.setAttribute('height', Math.round(opts.height || view[3]));
    clone.style.removeProperty('transform');
    if (opts.background) {
      clone.insertBefore(svgEl('rect', { x: view[0], y: view[1], width: view[2], height: view[3],
        fill: opts.background, 'class': 'ix-bg' }), clone.firstChild);
    }
    return new XMLSerializer().serializeToString(clone);
  }
  // HTML content (positioned boxes around an SVG) is wrapped in a foreignObject.
  function htmlSvgText(el, opts) {
    var w = opts.contentWidth, h = opts.contentHeight, view = opts.view || [0, 0, w, h];
    var clone = el.cloneNode(true);
    var from = [el].concat(Array.from(el.querySelectorAll('*')));
    var to = [clone].concat(Array.from(clone.querySelectorAll('*')));
    var drop = [];
    from.forEach(function (node, i) {
      if (getComputedStyle(node).display === 'none' || (node.classList && node.classList.contains('ix-ui'))) drop.push(to[i]);
      else if (to[i].classList) to[i].classList.remove('ix-hover', 'ix-rel', 'ix-hovering');
    });
    drop.forEach(function (n) { if (n !== clone) n.remove(); });
    clone.style.removeProperty('transform');
    var cs = getComputedStyle(el);
    clone.style.setProperty('font-family', cs.fontFamily);
    clone.style.setProperty('color', cs.color);
    clone.style.setProperty('margin', '0');
    var wrap = doc.createElementNS(XHTMLNS, 'div');
    wrap.appendChild(clone);
    var body = new XMLSerializer().serializeToString(wrap);
    var bg = opts.background ? '<rect x="' + view[0] + '" y="' + view[1] + '" width="' + view[2] + '" height="' + view[3] + '" fill="' + opts.background + '"/>' : '';
    return '<svg xmlns="' + SVGNS + '" width="' + Math.round(opts.width || view[2]) + '" height="' + Math.round(opts.height || view[3]) +
      '" viewBox="' + view.join(' ') + '">' + bg + '<foreignObject x="0" y="0" width="' + w + '" height="' + h + '">' + body + '</foreignObject></svg>';
  }
  function rasterize(svgString, width, height, done) {
    var scale = Math.max(1, Math.min(2, 8192 / Math.max(width, height, 1)));
    var img = new Image();
    img.onload = function () {
      var canvas = doc.createElement('canvas');
      canvas.width = Math.max(1, Math.round(width * scale));
      canvas.height = Math.max(1, Math.round(height * scale));
      var ctx = canvas.getContext('2d');
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      try { canvas.toBlob(function (blob) { done(blob); }, 'image/png'); } catch (err) { done(null); }
    };
    img.onerror = function () { done(null); };
    img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svgString);
  }
  function backgroundOf(el) {
    for (var n = el; n && n.nodeType === 1; n = n.parentNode) {
      var c = getComputedStyle(n).backgroundColor;
      if (c && c !== 'transparent' && !/rgba\(.*,\s*0\)$/.test(c)) return c;
    }
    return '#ffffff';
  }

  // ------------------------------------------------------------------ the page controller
  function create(o) {
    o = o || {};
    var main = o.main || doc.querySelector('main') || doc.body;
    var scope = o.scope || main;
    var stage = o.stage || null;
    var engine = o.engine || null;          // external pan/zoom (d3.zoom, canvas, time scale)
    var mode = engine ? 'external' : (o.transform ? 'apply' : 'css');
    var k = 1, x = 0, y = 0, fitK = 1, fitted = true;
    var hiddenCats = new Set(), collapsed = new Set(), off = new Set();
    var nodes = new Map(), groups = new Map(), groupParents = new Map(), edges = [], cats = [];
    var foldButtons = new Map(), legendButtons = [], groupButtons = new Map();
    var hoverItem = null, panning = false, hoverPaused = false;
    var api = {};

    function content() { return o.content ? o.content() : (stage && (stage.querySelector('svg') || stage.firstElementChild)); }
    function size() {
      if (o.size) return o.size();
      var c = content();
      if (c && c.viewBox && c.viewBox.baseVal && c.viewBox.baseVal.width) return [c.viewBox.baseVal.width, c.viewBox.baseVal.height];
      return c ? [c.offsetWidth || 800, c.offsetHeight || 600] : [800, 600];
    }
    function box() { var r = main.getBoundingClientRect(); return { w: r.width, h: r.height, left: r.left, top: r.top }; }

    // ---------------------------------------------------------------- pan and zoom
    var readout = null;
    function showZoom(scale) { if (readout) readout.textContent = Math.round(scale * 100) + '%'; }
    function render() {
      if (foldK !== k) { foldK = k; if (foldButtons.size) placeFolds(); }
      if (mode === 'css' && stage) stage.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + k + ')';
      else if (mode === 'apply') o.transform(k, x, y);
      showZoom(k);
      hideTip();
    }
    function fit() {
      if (engine) { engine.fit(); fitted = true; return; }
      var b = box(), s = size(), inset = o.inset ? o.inset() : 0, pad = o.padding == null ? 16 : o.padding;
      var w = Math.max(120, b.w - inset - 2 * pad), h = Math.max(120, b.h - 2 * pad);
      var byWidth = o.fitMode === 'width';
      fitK = Math.min(w / s[0], byWidth ? Infinity : h / s[1], o.maxFit || 1.6);
      k = fitK;
      x = pad + (w - s[0] * k) / 2;
      // a tall drawing fitted to its width starts at the top; the reader scrolls down by panning
      y = byWidth && s[1] * k > h ? pad : pad + (h - s[1] * k) / 2;
      fitted = true;
      render();
    }
    function zoomBy(f, px, py) {
      if (engine) { engine.zoomBy(f, px, py); fitted = false; return; }
      var b = box(), cx = px == null ? b.w / 2 : px, cy = py == null ? b.h / 2 : py;
      var nk = Math.max(o.minZoom || 0.05, Math.min(o.maxZoom || 8, k * f));
      x = cx - (cx - x) / k * nk;
      y = cy - (cy - y) / k * nk;
      k = nk;
      fitted = false;
      render();
    }
    function panBy(dx, dy) { x += dx; y += dy; fitted = false; render(); }
    function view() {
      if (engine && engine.view) return engine.view();
      var b = box();
      return { k: k, x: x, y: y, region: [-x / k, -y / k, b.w / k, b.h / k], width: b.w, height: b.h };
    }
    function setView(v) {
      if (engine) { if (engine.setView) engine.setView(v); return; }
      k = v.k; x = v.x; y = v.y; fitted = false; render();
    }
    function reset() {
      showAll();
      if (o.onReset) o.onReset();
      if (engine && engine.reset) engine.reset(); else fit();
      fitted = true;
    }

    var pointers = new Map(), start = null, pinch = null, suppressClick = false;
    var NOPAN = 'button,input,select,textarea,a,summary,details,label,[contenteditable],.ix-ui,[data-ix-nopan]' + (o.noPan ? ',' + o.noPan : '');
    if (mode !== 'external') {
      main.classList.add('ix-pan');
      main.addEventListener('pointerdown', function (e) {
        if (e.button !== 0 && e.pointerType === 'mouse') return;
        if (e.target.closest && e.target.closest(NOPAN)) return;
        pointers.set(e.pointerId, [e.clientX, e.clientY]);
        suppressClick = false;
        if (pointers.size === 1) start = { id: e.pointerId, x: e.clientX, y: e.clientY, moved: 0 };
        else if (pointers.size === 2) {
          var p = Array.from(pointers.values());
          pinch = { d: Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]), mx: (p[0][0] + p[1][0]) / 2, my: (p[0][1] + p[1][1]) / 2 };
        }
      });
      main.addEventListener('pointermove', function (e) {
        if (!pointers.has(e.pointerId)) return;
        var last = pointers.get(e.pointerId);
        pointers.set(e.pointerId, [e.clientX, e.clientY]);
        if (pointers.size >= 2 && pinch) {
          var p = Array.from(pointers.values()), b = box();
          var d = Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]), mx = (p[0][0] + p[1][0]) / 2, my = (p[0][1] + p[1][1]) / 2;
          if (pinch.d > 0) zoomBy(d / pinch.d, mx - b.left, my - b.top);
          panBy(mx - pinch.mx, my - pinch.my);
          pinch = { d: d, mx: mx, my: my };
          suppressClick = true;
          return;
        }
        if (!start || start.id !== e.pointerId) return;
        start.moved += Math.abs(e.clientX - last[0]) + Math.abs(e.clientY - last[1]);
        if (!panning && start.moved > 4) {
          panning = true;
          main.classList.add('ix-panning');
          try { main.setPointerCapture(e.pointerId); } catch (err) { /* pointer already gone */ }
        }
        if (panning) panBy(e.clientX - last[0], e.clientY - last[1]);
      });
      var endPointer = function (e) {
        pointers.delete(e.pointerId);
        if (pointers.size < 2) pinch = null;
        if (start && start.id === e.pointerId) {
          if (panning) suppressClick = true;
          panning = false;
          start = null;
          main.classList.remove('ix-panning');
        }
      };
      main.addEventListener('pointerup', endPointer);
      main.addEventListener('pointercancel', endPointer);
      main.addEventListener('click', function (e) {
        if (suppressClick) { suppressClick = false; e.stopPropagation(); e.preventDefault(); }
      }, true);
      main.addEventListener('wheel', function (e) {
        if (e.target.closest && e.target.closest('.ix-ui,aside,[data-ix-nopan]')) return;
        e.preventDefault();
        var b = box(), f = Math.exp(-(e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY) * (e.ctrlKey ? 0.01 : 0.0015));
        zoomBy(f, e.clientX - b.left, e.clientY - b.top);
      }, { passive: false });
      window.addEventListener('resize', function () { if (fitted) fit(); });
    }

    // ---------------------------------------------------------------- the drawing's items
    function ancestors(gid, seen) {
      seen = seen || new Set();
      (groupParents.get(gid) || []).forEach(function (p) { if (!seen.has(p)) { seen.add(p); ancestors(p, seen); } });
      return seen;
    }
    function groupsOf(el) {
      var all = new Set();
      words(el.getAttribute('data-ix-in')).forEach(function (g) { all.add(g); ancestors(g, all); });
      return all;
    }
    function refresh() {
      nodes = new Map(); groups = new Map(); groupParents = new Map(); edges = [];
      scope.querySelectorAll('[data-ix-group]').forEach(function (el) {
        var id = el.getAttribute('data-ix-group');
        if (!groups.has(id)) groups.set(id, []);
        groups.get(id).push(el);
        groupParents.set(id, words(el.getAttribute('data-ix-in')));
      });
      scope.querySelectorAll('[data-ix-node]').forEach(function (el) {
        var id = el.getAttribute('data-ix-node');
        if (!nodes.has(id)) nodes.set(id, []);
        nodes.get(id).push(el);
      });
      scope.querySelectorAll('[data-ix-from][data-ix-to]').forEach(function (el) {
        edges.push({ el: el, from: el.getAttribute('data-ix-from'), to: el.getAttribute('data-ix-to'), cat: el.getAttribute('data-ix-cat') });
      });
      var known = new Map();
      (o.cats || []).forEach(function (c) { known.set(c.key, c); });
      scope.querySelectorAll('[data-ix-cat]').forEach(function (el) {
        var key = el.getAttribute('data-ix-cat');
        if (key && !known.has(key)) known.set(key, { key: key, label: key });
      });
      cats = Array.from(known.values()).filter(function (c) {
        return !!scope.querySelector('[data-ix-cat="' + (window.CSS && CSS.escape ? CSS.escape(c.key) : c.key) + '"]');
      });
      if (o.folds !== false) addFolds();
      buildShowMenu();
      apply();
    }
    function members(gid) {
      var ids = [];
      nodes.forEach(function (els, id) { if (groupsOf(els[0]).has(gid)) ids.push(id); });
      return ids;
    }
    function apply() {
      var hiddenNodes = new Set(), hiddenGroups = new Set();
      // a group hidden by its category takes its nested groups with it
      var catHidden = new Set();
      groups.forEach(function (els, gid) {
        els.forEach(function (el) { if (hiddenCats.has(el.getAttribute('data-ix-cat'))) catHidden.add(gid); });
      });
      groups.forEach(function (els, gid) {
        var hide = catHidden.has(gid);
        ancestors(gid).forEach(function (g) { if (collapsed.has(g) || catHidden.has(g)) hide = true; });
        if (hide) hiddenGroups.add(gid);
        els.forEach(function (el) {
          el.classList.toggle('ix-hidden', hide);
          el.classList.toggle('ix-collapsed', collapsed.has(gid));
        });
      });
      nodes.forEach(function (els, id) {
        var hide = off.has(id);
        els.forEach(function (el) { if (hiddenCats.has(el.getAttribute('data-ix-cat'))) hide = true; });
        groupsOf(els[0]).forEach(function (g) { if (collapsed.has(g) || hiddenGroups.has(g)) hide = true; });
        if (hide) hiddenNodes.add(id);
        els.forEach(function (el) { el.classList.toggle('ix-hidden', hide); });
      });
      var gone = function (id) { return hiddenNodes.has(id) || hiddenGroups.has(id); };
      edges.forEach(function (e) {
        e.el.classList.toggle('ix-hidden', hiddenCats.has(e.cat) || gone(e.from) || gone(e.to));
      });
      foldButtons.forEach(function (fold, gid) { updateFold(fold, gid); });
      legendButtons.forEach(function (b) { b.setAttribute('aria-pressed', String(!hiddenCats.has(b.getAttribute('data-ix-key')))); });
      groupButtons.forEach(function (b, gid) {
        b.setAttribute('aria-expanded', String(!collapsed.has(gid)));
        b.firstChild.textContent = collapsed.has(gid) ? '▸ ' : '▾ ';
      });
      var count = hiddenCats.size + collapsed.size + off.size;
      if (showSummary) showSummary.textContent = count ? 'Show (' + count + ' off)' : 'Show';
      if (showAllBtn) showAllBtn.disabled = !count;
      api.hiddenNodes = hiddenNodes;
      if (o.onChange) o.onChange(state());
    }
    function setCat(key, visible) { if (visible) hiddenCats.delete(key); else hiddenCats.add(key); apply(); }
    function toggleCat(key) { setCat(key, hiddenCats.has(key)); }
    function setCollapsed(gid, on) { if (on) collapsed.add(gid); else collapsed.delete(gid); apply(); }
    function toggleGroup(gid) { setCollapsed(gid, !collapsed.has(gid)); }
    function setHidden(id, on) { if (on) off.add(id); else off.delete(id); apply(); }
    function showAll() { hiddenCats.clear(); collapsed.clear(); off.clear(); apply(); }

    // a ± button on each group: SVG groups get an SVG button, HTML groups a <button>
    function addFolds() {
      foldButtons.forEach(function (f) { f.remove(); });
      foldButtons = new Map();
      groups.forEach(function (els, gid) {
        if (!members(gid).length) return;
        var el = els[0], fold;
        var name = el.getAttribute('data-ix-label') || gid;
        if (el instanceof SVGElement) {
          var bb;
          try { bb = el.getBBox(); } catch (err) { return; }
          if (!bb || !bb.width) return;
          fold = svgEl('g', { 'class': 'ix-fold ix-ui', role: 'button', tabindex: '0' });
          fold.appendChild(svgEl('rect', { width: 24, height: 18, rx: 5 }));
          var t = svgEl('text', { x: 12, y: 13, 'text-anchor': 'middle' });
          fold.appendChild(t);
          // a group drawn as a bare shape (<rect>, <path>) cannot hold children: sit beside it
          if (/^(g|svg|a)$/i.test(el.tagName)) el.appendChild(fold);
          else el.parentNode.insertBefore(fold, el.nextSibling);
        } else {
          fold = make('button', 'ix-fold ix-ui');
          fold.type = 'button';
          el.appendChild(fold);
        }
        fold.setAttribute('data-ix-fold', gid);
        fold.setAttribute('data-ix-name', name);
        var act = function (e) { e.stopPropagation(); e.preventDefault(); toggleGroup(gid); };
        fold.addEventListener('click', act);
        fold.addEventListener('pointerdown', function (e) { e.stopPropagation(); });
        fold.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') act(e); });
        fold._ixGroup = el;
        foldButtons.set(gid, fold);
      });
      placeFolds();
    }
    // An SVG fold sits at its group's top-right corner, or where o.foldAt(el, bbox, gid, scale) says
    // ({x, y}: the button's top-left in the group's units). In css and transform modes it
    // grows as the drawing zooms out, so it stays a usable size on screen.
    var foldK = 1;
    function foldScale() {
      if (typeof o.foldScale === 'function') return o.foldScale();
      if (o.foldScale === false || engine) return 1;
      return Math.min(o.maxFoldScale || 3, Math.max(1, 1 / foldK));
    }
    function placeFolds() {
      var sc = foldScale();
      foldButtons.forEach(function (fold, gid) {
        if (!(fold instanceof SVGElement)) return;
        var el = fold._ixGroup, bb, at = null;
        fold.style.setProperty('display', 'none');
        try { bb = el.getBBox(); } catch (err) { bb = null; }
        fold.style.removeProperty('display');
        if (!bb) return;
        if (o.foldAt) at = o.foldAt(el, bb, gid, sc);
        if (!at) at = { x: bb.x + bb.width - 6 - 24 * sc, y: bb.y + 6 * sc };
        fold.setAttribute('transform', 'translate(' + (+at.x).toFixed(2) + ',' + (+at.y).toFixed(2) + ')' + (sc !== 1 ? ' scale(' + sc.toFixed(3) + ')' : ''));
      });
    }
    function updateFold(fold, gid) {
      var shut = collapsed.has(gid), name = fold.getAttribute('data-ix-name');
      var label = shut ? '+' + members(gid).length : '−';
      fold.setAttribute('aria-expanded', String(!shut));
      fold.setAttribute('aria-label', (shut ? 'Expand ' : 'Collapse ') + name);
      if (fold instanceof SVGElement) fold.querySelector('text').textContent = label;
      else fold.textContent = label;
    }
    // make an existing on-page legend entry toggle its category
    function bindLegend(el, key) {
      el.setAttribute('role', 'button');
      el.setAttribute('tabindex', '0');
      el.setAttribute('data-ix-key', key);
      el.classList.add('ix-legend-item');
      var act = function (e) { e.preventDefault(); e.stopPropagation(); toggleCat(key); };
      el.addEventListener('click', act);
      el.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') act(e); });
      legendButtons.push(el);
      el.setAttribute('aria-pressed', String(!hiddenCats.has(key)));
    }

    // ---------------------------------------------------------------- hover
    var tip = make('div', 'ix-tip ix-ui');
    tip.setAttribute('role', 'tooltip');
    tip.id = 'ix-tip';
    tip.hidden = true;
    doc.body.appendChild(tip);
    function hideTip() { tip.hidden = true; }
    function clearHover() {
      if (!hoverItem) return;
      hoverItem = null;
      scope.classList.remove('ix-hovering');
      scope.querySelectorAll('.ix-rel,.ix-hover').forEach(function (n) { n.classList.remove('ix-rel', 'ix-hover'); });
      hideTip();
    }
    function describe(el) {
      if (o.describe) { var d = o.describe(el); if (d) return d; }
      var title = el.getAttribute('data-ix-label');
      if (!title) {
        var t = el.querySelector && el.querySelector('title');
        title = t ? t.textContent : (el.textContent || '').trim().split('\n')[0];
      }
      var lines = String(el.getAttribute('data-ix-info') || '').split('\n').filter(Boolean);
      if (el.hasAttribute('data-ix-from')) {
        var a = nodes.get(el.getAttribute('data-ix-from')), b = nodes.get(el.getAttribute('data-ix-to'));
        var nm = function (els, id) { return els ? els[0].getAttribute('data-ix-label') || id : id; };
        lines.unshift(nm(a, el.getAttribute('data-ix-from')) + ' → ' + nm(b, el.getAttribute('data-ix-to')));
      }
      return { title: (title || '').slice(0, 120), lines: lines };
    }
    function relate(el) {
      var rel = [el];
      var mark = function (id) { (nodes.get(id) || []).concat(groups.get(id) || []).forEach(function (n) { rel.push(n); }); };
      if (el.hasAttribute('data-ix-node')) {
        var id = el.getAttribute('data-ix-node');
        mark(id);
        edges.forEach(function (e) {
          if (e.from === id || e.to === id) { rel.push(e.el); mark(e.from === id ? e.to : e.from); }
        });
      } else if (el.hasAttribute('data-ix-from')) {
        var from = el.getAttribute('data-ix-from'), to = el.getAttribute('data-ix-to');
        edges.forEach(function (e) { if (e.from === from && e.to === to) rel.push(e.el); });
        mark(from); mark(to);
      } else if (el.hasAttribute('data-ix-group')) {
        var gid = el.getAttribute('data-ix-group');
        members(gid).forEach(mark);
        edges.forEach(function (e) {
          var inside = function (nid) { var n = nodes.get(nid); return n && groupsOf(n[0]).has(gid); };
          if (inside(e.from) && inside(e.to)) rel.push(e.el);
        });
      }
      return rel;
    }
    var ITEM = '[data-ix-node],[data-ix-from][data-ix-to],[data-ix-group]';
    function setHover(el, e) {
      if (el !== hoverItem) {
        clearHover();
        hoverItem = el;
        scope.classList.add('ix-hovering');
        el.classList.add('ix-hover');
        relate(el).forEach(function (n) { n.classList.add('ix-rel'); });
        var d = describe(el);
        tip.textContent = '';
        tip.appendChild(make('b', '', d.title || ''));
        (d.lines || []).slice(0, 8).forEach(function (line) { tip.appendChild(make('div', 'ix-sub', line)); });
        if (o.onHover) o.onHover(el);
      }
      if (o.tooltip === false) return;
      tip.hidden = false;
      var tw = tip.offsetWidth, th = tip.offsetHeight;
      var left = e.clientX + 14, top = e.clientY + 14;
      if (left + tw > window.innerWidth - 4) left = Math.max(4, e.clientX - tw - 14);
      if (top + th > window.innerHeight - 4) top = Math.max(4, e.clientY - th - 14);
      tip.style.left = left + 'px';
      tip.style.top = top + 'px';
    }
    // listened for on the document, so setScope() can move hover to another drawing
    if (o.hover !== false) {
      doc.addEventListener('pointermove', function (e) {
        if (hoverPaused || panning || pointers.size > 1 || e.pointerType === 'touch') return;
        var el = e.target.closest && e.target.closest(ITEM);
        if (el && el.closest('.ix-ui')) el = null;
        if (el && scope.contains(el)) setHover(el, e); else clearHover();
      });
      doc.addEventListener('pointerout', function (e) { if (!e.relatedTarget) clearHover(); });
    }
    // while the page drags something (a node, a slider) the tooltip would only get in the way
    function pauseHover(on) { hoverPaused = !!on; if (on) clearHover(); }
    // pages with several drawings (one per view) point the helper at the one on screen
    function setScope(el) {
      if (!el || el === scope) return;
      clearHover();
      scope.querySelectorAll('.ix-hidden,.ix-collapsed').forEach(function (n) { n.classList.remove('ix-hidden', 'ix-collapsed'); });
      foldButtons.forEach(function (f) { f.remove(); });
      foldButtons = new Map();
      scope = el;
      refresh();
    }

    // ---------------------------------------------------------------- exports
    var nameOf = function () { return (typeof o.name === 'function' ? o.name() : o.name) || doc.title || 'diagram'; };
    function fullSvgText() {
      clearHover();
      if (o.svgText) return o.svgText();
      var c = content(), s = size();
      if (!c) return '';
      if (c instanceof SVGSVGElement) return svgText(c, {});
      return htmlSvgText(c, { contentWidth: s[0], contentHeight: s[1], background: backgroundOf(c) });
    }
    function viewSvgText() {
      clearHover();
      var c = content(), v = view(), bg = backgroundOf(main), s = size();
      if (o.viewSvgText) return o.viewSvgText(v, bg);
      if (!c) return '';
      if (mode === 'external' && c instanceof SVGSVGElement) return svgText(c, { width: c.clientWidth, height: c.clientHeight, view: [0, 0, c.clientWidth, c.clientHeight], background: bg });
      if (c instanceof SVGSVGElement) {
        var vb = c.viewBox.baseVal, sx = vb && vb.width ? vb.width / s[0] : 1, sy = vb && vb.height ? vb.height / s[1] : 1;
        var r = v.region;
        return svgText(c, { view: [(vb ? vb.x : 0) + r[0] * sx, (vb ? vb.y : 0) + r[1] * sy, r[2] * sx, r[3] * sy], width: v.width, height: v.height, background: bg });
      }
      return htmlSvgText(c, { contentWidth: s[0], contentHeight: s[1], view: v.region, width: v.width, height: v.height, background: bg });
    }
    function pngBlob(full, done) {
      if (!full && o.screenshot) { o.screenshot(done); return; }
      var text = full ? fullSvgText() : viewSvgText();
      var m = /width="([\d.]+)"[^>]*height="([\d.]+)"/.exec(text.slice(0, 600));
      rasterize(text, m ? +m[1] : 800, m ? +m[2] : 600, done);
    }
    function htmlText() {
      clearHover();
      if (o.htmlText) return o.htmlText(state());
      var json = JSON.stringify(state()).replace(/</g, '\\u003c').replace(/>/g, '\\u003e').replace(/&/g, '\\u0026');
      var open = '<scr' + 'ipt type="application/json" id="' + STATE_ID + '">', close = '</scr' + 'ipt>';
      var page = (o.original ? o.original() : ORIGINAL);
      var at = page.indexOf(open);
      if (at >= 0) page = page.slice(0, at) + page.slice(page.indexOf(close, at) + close.length);
      return page.replace(/<body([^>]*)>/i, function (m) { return m + open + json + close; });
    }
    function exportAs(format) {
      closeMenus();
      if (o.beforeExport) o.beforeExport(format);
      if (format === 'svg') download(fullSvgText(), 'image/svg+xml', fileName(nameOf(), 'svg'));
      else if (format === 'png' || format === 'view' || format === 'screenshot') {
        pngBlob(format === 'png', function (blob) {
          if (blob) download(blob, 'image/png', fileName(format === 'png' ? nameOf() : nameOf() + '-view', 'png'));
        });
      } else if (format === 'html') download(htmlText(), 'text/html', fileName(nameOf(), 'html'));
      if (o.afterExport) o.afterExport(format);
    }

    // ---------------------------------------------------------------- state
    function state() {
      var s = { v: 1, hidden: Array.from(hiddenCats), collapsed: Array.from(collapsed), off: Array.from(off),
        theme: root.getAttribute('data-theme') };
      if (!engine) {
        var b = box(), sz = size(), fk = fitK || 1;
        s.view = fitted ? null : { z: k / fk, cx: (b.w / 2 - x) / k / sz[0], cy: (b.h / 2 - y) / k / sz[1] };
      } else if (engine.saveView) s.view = engine.saveView();
      if (o.save) s.extra = o.save();
      return s;
    }
    function restore(s) {
      if (!s || s.v !== 1) return;
      (s.hidden || []).forEach(function (c) { hiddenCats.add(c); });
      (s.collapsed || []).forEach(function (g) { collapsed.add(g); });
      (s.off || []).forEach(function (n) { off.add(n); });
      if (s.theme) root.setAttribute('data-theme', s.theme);
      apply();
      if (s.view && !engine) {
        fit();
        var b = box(), sz = size();
        k = fitK * s.view.z;
        x = b.w / 2 - s.view.cx * sz[0] * k;
        y = b.h / 2 - s.view.cy * sz[1] * k;
        fitted = false;
        render();
      } else if (s.view && engine && engine.loadView) engine.loadView(s.view);
      if (o.restore) o.restore(s.extra, s);
    }

    // ---------------------------------------------------------------- controls
    var bar = o.toolbar || null, showSummary = null, showAllBtn = null, showBody = null;
    if (!bar) {
      bar = make('div', 'ix-dock ix-ui');
      main.appendChild(bar);
    }
    var group = make('div', 'ix-bar ix-ui');
    group.setAttribute('role', 'group');
    group.setAttribute('aria-label', 'Diagram view');
    bar.appendChild(group);
    var want = o.controls || ['zoom', 'fit', 'reset', 'show', 'shot', 'export'];
    function btn(id, text, label, fn) {
      var b = make('button', '', text);
      b.type = 'button';
      b.id = id;
      if (label) { b.setAttribute('aria-label', label); b.title = label; }
      b.addEventListener('click', function (e) { e.stopPropagation(); if (!b.closest('details.ix-menu')) closeMenus(); fn(e); });
      return b;
    }
    function menu(id, label) {
      var d = make('details', 'ix-menu');
      d.id = id;
      var s = make('summary', '', label);
      var body = make('div', 'ix-pop');
      body.setAttribute('role', 'menu');
      d.appendChild(s);
      d.appendChild(body);
      d.addEventListener('toggle', function () {
        if (d.open) [].forEach.call(doc.querySelectorAll('details.ix-menu[open]'), function (m) { if (m !== d) m.open = false; });
      });
      return { el: d, summary: s, body: body };
    }
    function closeMenus() { [].forEach.call(doc.querySelectorAll('details.ix-menu[open]'), function (m) { m.open = false; }); }
    if (want.indexOf('zoom') >= 0) {
      group.appendChild(btn('ix-zout', '−', 'Zoom out (-)', function () { zoomBy(1 / 1.25); }));
      readout = make('span', 'ix-zoom', '100%');
      readout.id = 'ix-zoomval';
      readout.setAttribute('aria-live', 'polite');
      group.appendChild(readout);
      group.appendChild(btn('ix-zin', '+', 'Zoom in (+)', function () { zoomBy(1.25); }));
    }
    if (want.indexOf('fit') >= 0) group.appendChild(btn('ix-fit', 'Fit', 'Fit to view (0)', fit));
    if (want.indexOf('reset') >= 0) group.appendChild(btn('ix-reset', 'Reset', 'Reset view, show everything', reset));
    if (want.indexOf('show') >= 0) {
      var sm = menu('ix-show', 'Show');
      showSummary = sm.summary;
      showBody = sm.body;
      sm.el.classList.add('ix-legend');
      group.appendChild(sm.el);
    }
    function buildShowMenu() {
      if (!showBody) return;
      showBody.textContent = '';
      legendButtons = legendButtons.filter(function (b) { return !showBody.contains(b) && doc.contains(b); });
      groupButtons = new Map();
      if (cats.length) {
        // a category may name its own section ({key, label, section}); headings follow first use
        var heading = null;
        cats.slice().sort(function (a, b) {
          var order = function (c) { return cats.findIndex(function (d) { return (d.section || '') === (c.section || ''); }); };
          return order(a) - order(b);
        }).forEach(function (c) {
          var section = c.section || o.catsTitle || 'Categories';
          if (section !== heading) { showBody.appendChild(make('div', 'ix-h', section)); heading = section; }
          var b = make('button', 'ix-cat');
          b.type = 'button';
          b.setAttribute('role', 'menuitemcheckbox');
          b.setAttribute('data-ix-key', c.key);
          var sw = make('span', 'ix-swatch');
          if (c.color) sw.style.background = c.color;
          b.appendChild(sw);
          b.appendChild(doc.createTextNode(c.label || c.key));
          b.addEventListener('click', function (e) { e.stopPropagation(); toggleCat(c.key); });
          legendButtons.push(b);
          showBody.appendChild(b);
        });
      }
      var foldable = [];
      groups.forEach(function (els, gid) { if (members(gid).length) foldable.push([gid, els[0].getAttribute('data-ix-label') || gid]); });
      if (foldable.length) {
        showBody.appendChild(make('div', 'ix-h', o.groupsTitle || 'Groups'));
        foldable.forEach(function (g) {
          var b = make('button', 'ix-grp');
          b.type = 'button';
          b.setAttribute('data-ix-fold', g[0]);
          b.appendChild(doc.createTextNode('▾ '));
          b.appendChild(doc.createTextNode(g[1]));
          b.addEventListener('click', function (e) { e.stopPropagation(); toggleGroup(g[0]); });
          groupButtons.set(g[0], b);
          showBody.appendChild(b);
        });
      }
      if (!cats.length && !foldable.length) showBody.appendChild(make('div', 'ix-h', 'Nothing to hide'));
      showAllBtn = make('button', 'ix-all', 'Show all');
      showAllBtn.type = 'button';
      showAllBtn.id = 'ix-showall';
      showAllBtn.addEventListener('click', function (e) { e.stopPropagation(); showAll(); });
      showBody.appendChild(showAllBtn);
    }
    if (want.indexOf('shot') >= 0) group.appendChild(btn('ix-shot', 'Screenshot', 'PNG of the current view', function () { exportAs('view'); }));
    if (want.indexOf('export') >= 0) {
      var em = menu('ix-export', 'Export');
      [['svg', 'SVG'], ['png', 'PNG'], ['html', 'HTML (interactive)']].forEach(function (f) {
        var b = btn('ix-' + f[0], f[1], null, function () { exportAs(f[0]); });
        b.setAttribute('role', 'menuitem');
        em.body.appendChild(b);
      });
      group.appendChild(em.el);
    }
    doc.addEventListener('click', function (e) {
      if (!(e.target.closest && e.target.closest('details.ix-menu'))) closeMenus();
    });

    // ---------------------------------------------------------------- keyboard
    window.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        closeMenus();
        clearHover();
        if (o.onEscape) o.onEscape(e);
        return;
      }
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || editable(e.target)) return;
      if (o.keys === false) return;
      if (e.key === '+' || e.key === '=') { zoomBy(1.25); e.preventDefault(); }
      else if (e.key === '-' || e.key === '_') { zoomBy(1 / 1.25); e.preventDefault(); }
      else if (e.key === '0') { fit(); e.preventDefault(); }
    });

    // ---------------------------------------------------------------- go
    api = { main: main, get scope() { return scope; }, setScope: setScope, pauseHover: pauseHover, placeFolds: placeFolds, refresh: refresh, apply: apply, fit: fit, reset: reset, zoomBy: zoomBy, panBy: panBy,
      view: view, setView: setView, showZoom: showZoom, toggleCat: toggleCat, setCat: setCat, toggleGroup: toggleGroup,
      setCollapsed: setCollapsed, setHidden: setHidden, showAll: showAll, bindLegend: bindLegend, state: state,
      restore: restore, svgText: fullSvgText, viewSvgText: viewSvgText, htmlText: htmlText, pngBlob: pngBlob,
      exportAs: exportAs, download: function (c, m, ext) { download(c, m, fileName(nameOf(), ext)); },
      clearHover: clearHover, closeMenus: closeMenus,
      get fitted() { return fitted; }, get scale() { return engine && engine.scale ? engine.scale() : k; },
      get hiddenCats() { return hiddenCats; }, get collapsed() { return collapsed; }, get cats() { return cats; } };
    current = api;
    window.__ix = api;
    if (mode !== 'external') fit();
    refresh();
    if (saved) restore(saved);
    if (framed) window.parent.postMessage({ type: 'uml-mcp/plugin-ready', exports: ['svg', 'png', 'html'] }, '*');
    return api;
  }

  return {
    create: create, download: download, fileName: fileName, svgText: svgText, htmlSvgText: htmlSvgText,
    rasterize: rasterize, get original() { return ORIGINAL; }, get saved() { return saved; },
    get bridged() { return bridged; }
  };
})();
