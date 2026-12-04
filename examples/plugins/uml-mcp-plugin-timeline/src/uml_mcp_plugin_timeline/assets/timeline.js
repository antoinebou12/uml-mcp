/* Interactive timeline: zoom (quarters, months, weeks, days), pan, filters, detail card,
 * dependency chains, a "now" button, light and dark.
 *
 * The shared UmlInteract helper (inlined above this script) adds the common controls: zoom
 * buttons and readout, Fit, Reset, the Show menu (statuses, dependency arrows and lanes as
 * collapsible groups), hover highlights with a tooltip, Screenshot and Export (SVG, PNG,
 * interactive HTML), and the MCP App viewer bridge. The time scale stays this page's own
 * engine: the helper drives it through `engine`, and every re-render calls `ix.refresh()`.
 *
 * The SVG is redrawn from the data on every change with the same layout and arrow routing
 * as the static renderer (svg.py). Text is only ever set with textContent, never as markup.
 */
(function () {
  'use strict';

  var NS = 'http://www.w3.org/2000/svg';
  var DATA = JSON.parse(document.getElementById('spec').textContent);
  var TL = DATA.timeline, PALETTES = DATA.palettes, LEVELS = DATA.levels, LABELS = DATA.statusLabels;
  var ROW = 30, BAR = 18, AXIS = 44, HEADER = 62, LEGEND = 46, CHAR = 6.6, MIN_PPD = 0.25, MAX_PPD = 60;
  var MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var FULL = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September',
    'October', 'November', 'December'];
  var MAJOR = { day: 'month', week: 'month', month: 'year', quarter: 'year' };
  var FONT = "system-ui, -apple-system, 'Segoe UI', Helvetica, Arial, sans-serif";

  var root = document.documentElement;
  var view = document.getElementById('view');
  var stage = document.getElementById('stage');
  var card = document.getElementById('card');
  var ix = null;
  var LABEL_HALF = 7, LANE_GAP = ROW / 2, PHASE_CHAR = CHAR * 10 / 12 + 0.8;
  if (window.self !== window.top) root.setAttribute('data-embedded', '1');
  if (root.getAttribute('data-auto') === '1' && window.matchMedia &&
      window.matchMedia('(prefers-color-scheme: light)').matches) root.setAttribute('data-theme', 'light');

  // ---- dates (epoch days, UTC) -------------------------------------------------------------
  function dateOf(day) { return new Date(day * 86400000); }
  function dayOf(y, m, d) { return Math.round(Date.UTC(y, m, d) / 86400000); }
  function todayDay() {
    if (TL.today !== null && TL.today !== undefined) return TL.today;
    var now = new Date();
    return dayOf(now.getFullYear(), now.getMonth(), now.getDate());
  }
  function tickUnit(ppd) {
    if (ppd >= 22) return 'day';
    if (ppd >= 6.5) return 'week';
    if (ppd >= 1.15) return 'month';
    if (ppd >= 0.33) return 'quarter';
    return 'year';
  }
  function floorUnit(day, unit) {
    var d = dateOf(day), y = d.getUTCFullYear(), m = d.getUTCMonth();
    if (unit === 'day') return day;
    if (unit === 'week') return day - ((d.getUTCDay() + 6) % 7);
    if (unit === 'month') return dayOf(y, m, 1);
    if (unit === 'quarter') return dayOf(y, m - (m % 3), 1);
    return dayOf(y, 0, 1);
  }
  function nextUnit(day, unit) {
    if (unit === 'day') return day + 1;
    if (unit === 'week') return day + 7;
    var d = dateOf(day), add = unit === 'month' ? 1 : unit === 'quarter' ? 3 : 12;
    return dayOf(d.getUTCFullYear(), d.getUTCMonth() + add, 1);
  }
  function tickLabel(day, unit) {
    var d = dateOf(day);
    if (unit === 'day') return String(d.getUTCDate());
    if (unit === 'week') return MONTHS[d.getUTCMonth()] + ' ' + d.getUTCDate();
    if (unit === 'month') return MONTHS[d.getUTCMonth()];
    if (unit === 'quarter') return 'Q' + (Math.floor(d.getUTCMonth() / 3) + 1);
    return String(d.getUTCFullYear());
  }
  function majorLabel(day, unit) {
    var d = dateOf(day);
    return unit === 'month' ? FULL[d.getUTCMonth()] + ' ' + d.getUTCFullYear() : String(d.getUTCFullYear());
  }
  function fmt(day) { var d = dateOf(day); return MONTHS[d.getUTCMonth()] + ' ' + d.getUTCDate() + ', ' + d.getUTCFullYear(); }
  function textWidth(text, size) { return text.length * CHAR * (size || 12) / 12; }

  // ---- data -----------------------------------------------------------------------------------
  var items = TL.items, byId = {}, lanesById = {}, dependents = {};
  items.forEach(function (i) { byId[i.id] = i; dependents[i.id] = []; });
  TL.lanes.forEach(function (l) { lanesById[l.id] = l; });
  items.forEach(function (i) { i.depends_on.forEach(function (d) { dependents[d].push(i.id); }); });
  var FIRST = Math.min.apply(null, items.map(function (i) { return i.start; }));
  var LAST = Math.max.apply(null, items.map(function (i) { return i.end; })) + 1;
  function closure(id, next) {
    var seen = {}, todo = [id];
    while (todo.length) next(todo.pop()).forEach(function (n) { if (!seen[n]) { seen[n] = true; todo.push(n); } });
    return seen;
  }

  // ---- state --------------------------------------------------------------------------------
  var S = { ppd: 3, t0: FIRST, sy: 0, selected: null, lane: '', owner: '', status: '', fitted: true };
  var laneGroup = {};
  TL.lanes.forEach(function (l, n) { laneGroup[l.id] = 'lane' + n; });
  // hidden by the helper (Show menu, legend, collapsed lane): drawn but not packed
  function ixHidden(i) {
    return !!ix && (ix.hiddenCats.has(i.status) || ix.collapsed.has(laneGroup[i.lane]));
  }
  function depsHidden() { return !!ix && ix.hiddenCats.has('deps'); }
  function ixSig() {
    return ix ? JSON.stringify([Array.from(ix.hiddenCats).sort(), Array.from(ix.collapsed).sort()]) : '';
  }
  function theme() { return root.getAttribute('data-theme') === 'light' ? 'light' : 'dark'; }
  function gutter() { return view.clientWidth < 640 ? 108 : 168; }
  function visible(i) {
    if (S.lane && i.lane !== S.lane) return false;
    if (S.status && i.status !== S.status) return false;
    if (S.owner && i.kind !== 'phase' && i.owner !== S.owner) return false;
    return true;
  }
  function visibleLanes() { return TL.lanes.filter(function (l) { return !S.lane || l.id === S.lane; }); }

  // ---- layout (mirrors svg.layout) -------------------------------------------------------------
  function layout(list, X, laneIds, top) {
    var boxes = [], placed = {}, phases = [], y = top, maxRight = 0;
    laneIds.forEach(function (laneId) {
      var own = list.filter(function (i) { return i.lane === laneId; });
      var lanePhases = own.filter(function (i) { return i.kind === 'phase'; });
      var rest = own.filter(function (i) { return i.kind !== 'phase'; }).sort(function (a, b) {
        return a.start - b.start || b.end - a.end;
      });
      var shown = lanePhases.filter(function (i) { return !ixHidden(i); });
      var pad = shown.length ? 20 : 8, rows = [], slots = [];
      rest.forEach(function (item) {
        var w = textWidth(item.name), x0, x1, inside, extent;
        if (item.point) {
          var cx = X(item.start + 0.5);
          x0 = cx - 8; x1 = cx + 8; inside = false; extent = cx + 12 + w;
        } else {
          x0 = X(item.start); x1 = X(item.end + 1);
          inside = w + 16 <= x1 - x0;
          extent = inside ? x1 : x1 + 6 + w;
        }
        if (ixHidden(item)) { slots.push([item, x0, x1, inside, 0]); return; }
        var row = rows.length;
        for (var r = 0; r < rows.length; r++) if (rows[r] <= x0 - 4) { row = r; break; }
        if (row === rows.length) rows.push(0);
        rows[row] = extent + 10;
        maxRight = Math.max(maxRight, item.point ? extent + 2 : extent);
        slots.push([item, x0, x1, inside, row]);
      });
      var box = { id: laneId, y: y, height: pad + Math.max(1, rows.length) * ROW + 8 };
      boxes.push(box);
      slots.forEach(function (s) {
        placed[s[0].id] = { item: s[0], x0: s[1], x1: s[2], y: y + pad + s[4] * ROW + ROW / 2, inside: s[3] };
      });
      lanePhases.forEach(function (p) { phases.push([p, box]); });
      y += box.height;
    });
    return { boxes: boxes, placed: placed, phases: phases, right: maxRight };
  }
  // ---- boxes and arrow routing (mirrors svg.mark_box, label_box, phase_labels, route) --------
  function box(x0, y0, x1, y1, kind, id) { return { x0: x0, y0: y0, x1: x1, y1: y1, kind: kind || '', id: id || '' }; }
  function hits(a, b, pad) {
    pad = pad || 0;
    return a.x0 - pad < b.x1 && b.x0 < a.x1 + pad && a.y0 - pad < b.y1 && b.y0 < a.y1 + pad;
  }
  function markBox(p) {
    var cx = (p.x0 + p.x1) / 2, cy = p.y;
    if (p.item.kind === 'milestone') return box(cx - 8, cy - 8, cx + 8, cy + 8, 'mark', p.item.id);
    if (p.item.kind === 'release') return box(cx - 1, cy - 10, cx + 11, cy + 12.2, 'mark', p.item.id);
    return box(p.x0, cy - BAR / 2, p.x0 + Math.max(2, p.x1 - p.x0), cy + BAR / 2, 'mark', p.item.id);
  }
  // a bar that starts left of the view keeps its name in sight, inside the bar
  function labelX(p, G) {
    var cx = (p.x0 + p.x1) / 2;
    if (p.item.kind === 'milestone') return cx + 12;
    if (p.item.kind === 'release') return cx + 14;
    if (!p.inside) return p.x1 + 6;
    return Math.max(p.x0 + 10, Math.min(G + 8, p.x1 - textWidth(p.item.name) - 10));
  }
  function labelBox(p, G) {
    var x = labelX(p, G);
    return box(x, p.y - LABEL_HALF, x + textWidth(p.item.name), p.y + LABEL_HALF, 'label', p.item.id);
  }
  function phaseLabels(phases, X, left) {
    var ends = {}, out = [];
    phases.slice().sort(function (a, b) { return a[1].y - b[1].y || a[0].start - b[0].start; }).forEach(function (pb) {
      var item = pb[0], b = pb[1], x0 = left === undefined ? X(item.start) : Math.max(X(item.start), left);
      var x = Math.max(x0 + 8, (ends[b.id] === undefined ? -Infinity : ends[b.id]) + 12);
      var w = item.name.length * PHASE_CHAR;
      ends[b.id] = x + w;
      out.push([item, b, box(x, b.y + 7, x + w, b.y + 18, 'phase', item.id)]);
    });
    return out;
  }
  function obstacles(placed, phaseBoxes, G) {
    var found = [];
    Object.keys(placed).forEach(function (id) {
      var p = placed[id];
      if (ixHidden(p.item)) return;
      found.push(markBox(p), labelBox(p, G));
    });
    return found.concat(phaseBoxes);
  }
  function segments(points, pad) {
    var out = [];
    for (var n = 1; n < points.length; n++) {
      var a = points[n - 1], b = points[n];
      out.push(box(Math.min(a[0], b[0]) - pad, Math.min(a[1], b[1]) - pad, Math.max(a[0], b[0]) + pad, Math.max(a[1], b[1]) + pad));
    }
    return out;
  }
  function collisions(points, walls) {
    var count = 0;
    segments(points, 1.5).forEach(function (s) { walls.forEach(function (w) { if (hits(s, w)) count++; }); });
    return count;
  }
  function tidy(points) {
    var out = [];
    points.forEach(function (pt) {
      var last = out[out.length - 1];
      if (last && Math.abs(last[0] - pt[0]) < 0.01 && Math.abs(last[1] - pt[1]) < 0.01) return;
      if (out.length >= 2) {
        var a = out[out.length - 2], b = last;
        if ((Math.abs(a[0] - b[0]) < 0.01 && Math.abs(b[0] - pt[0]) < 0.01) ||
            (Math.abs(a[1] - b[1]) < 0.01 && Math.abs(b[1] - pt[1]) < 0.01)) { out[out.length - 1] = pt; return; }
      }
      out.push(pt);
    });
    return out;
  }
  /* The plain elbow when nothing is in its way; otherwise leave `a` between its bar and its
   * name (or from a marker's top or bottom), run along the free channel between rows, cross
   * rows where no bar or name is, and come into `b` from its left. */
  function route(a, b, blocks) {
    var walls = (blocks || []).filter(function (o) { return !(o.kind === 'mark' && (o.id === a.item.id || o.id === b.item.id)); });
    var ay = a.y, by = b.y, bx = b.x0, xe = bx - 10, down = by >= ay;
    var cy1 = down ? ay + LANE_GAP : ay - LANE_GAP;
    var cy2 = by !== ay ? (by > ay ? by - LANE_GAP : by + LANE_GAP) : cy1;
    var start, xs;
    if (a.item.point) {
      var mark = markBox(a);
      xs = (a.x0 + a.x1) / 2;
      start = [[xs, down ? mark.y1 : mark.y0]];
    } else {
      var ax = a.x1;
      xs = ax + 3;
      start = [[ax, ay]];
      if (ay === by && bx - ax >= 14) {
        var straight = [[ax, ay], [bx - 1, by]];
        if (!collisions(straight, walls)) return straight;
      }
      if (bx - ax >= 14) {
        var mx = Math.max(ax + 6, bx - 10), elbow = [[ax, ay], [mx, ay], [mx, by], [bx - 1, by]];
        if (!collisions(elbow, walls)) return tidy(elbow);
      }
      start.push([xs, ay]);
    }
    var lo = Math.min(cy1, cy2), hi = Math.max(cy1, cy2);
    var band = walls.filter(function (o) { return o.y1 > lo && o.y0 < hi; });
    var xv = xe;
    if (band.length) {
      var options = [xe, xs];
      band.forEach(function (o) { options.push(o.x0 - 4, o.x1 + 4); });
      var best = null, bestCost = null;
      options.forEach(function (x) {
        if (!band.every(function (o) { return !(o.x0 - 2 < x && x < o.x1 + 2); })) return;
        var cost = [Math.abs(xs - x) + Math.abs(x - xe), Math.abs(x - xe)];
        if (best === null || cost[0] < bestCost[0] || (cost[0] === bestCost[0] && cost[1] < bestCost[1])) { best = x; bestCost = cost; }
      });
      if (best !== null) xv = best;
    }
    return tidy(start.concat([[xs, cy1], [xv, cy1], [xv, cy2], [xe, cy2], [xe, by], [bx - 1, by]]));
  }
  function pathOf(points) {
    var x = points[0][0], y = points[0][1], out = 'M' + x.toFixed(1) + ' ' + y.toFixed(1);
    for (var n = 1; n < points.length; n++) {
      var px = points[n][0], py = points[n][1];
      out += Math.abs(py - y) < 0.01 ? 'H' + px.toFixed(1) : 'V' + py.toFixed(1);
      x = px; y = py;
    }
    return out;
  }

  // ---- drawing ------------------------------------------------------------------------------------
  function el(tag, attrs, parent, text) {
    var n = document.createElementNS(NS, tag);
    for (var k in attrs) if (attrs[k] !== undefined && attrs[k] !== null) n.setAttribute(k, attrs[k]);
    if (text !== undefined) n.textContent = text;
    if (parent) parent.appendChild(n);
    return n;
  }
  function chain() {
    if (!S.selected) return null;
    var up = closure(S.selected, function (id) { return byId[id].depends_on; });
    var down = closure(S.selected, function (id) { return dependents[id]; });
    return { up: up, down: down };
  }
  function inChain(c, id) { return !c || id === S.selected || c.up[id] || c.down[id]; }
  function edgeOn(c, from, to) {
    if (!c) return false;
    var upEdge = c.up[from] && (to === S.selected || c.up[to]);
    var downEdge = (from === S.selected || c.down[from]) && c.down[to];
    return !!(upEdge || downEdge);
  }

  /* o.full: the whole timeline for export (title, axis, every lane, legend) instead of the view. */
  function draw(o) {
    o = o || {};
    var pal = PALETTES[theme()], full = !!o.full;
    var list = items.filter(visible), lanes = visibleLanes();
    // the export leaves out what the reader hid; the live view draws it for the helper to hide
    if (full) list = list.filter(function (i) { return !ixHidden(i); });
    var G = full ? 168 : gutter(), ppd = S.ppd;
    var unit = tickUnit(ppd);
    var left = full ? floorUnit(FIRST, unit) : S.t0;
    var lastFloor = floorUnit(LAST, unit);
    var right = full ? (lastFloor === LAST ? LAST : nextUnit(lastFloor, unit)) : null;
    var W = full ? Math.max(780, G + (right - left) * ppd + 24) : view.clientWidth;
    var H = view.clientHeight;
    if (!full) right = left + (W - G) / ppd;
    var head = full ? HEADER : 0, top = head + AXIS;
    function X(d) { return G + (d - left) * ppd; }
    var L = layout(list, X, lanes.map(function (l) { return l.id; }), top);
    var PL = phaseLabels(L.phases, X, full ? undefined : G);
    var blocks = obstacles(L.placed, PL.filter(function (n) { return !ixHidden(n[0]); }).map(function (n) { return n[2]; }), G);
    if (full) W = Math.max(W, L.right + 16);
    var bottom = L.boxes.length ? L.boxes[L.boxes.length - 1].y + L.boxes[L.boxes.length - 1].height : top;
    if (!full) S.sy = Math.max(0, Math.min(S.sy, bottom - H + 8));
    var shift = full ? 0 : -S.sy;
    var height = full ? bottom + LEGEND : H;
    var c = full ? null : chain();

    var svg = el('svg', { xmlns: NS, viewBox: '0 0 ' + Math.round(W) + ' ' + Math.round(height),
      width: Math.round(W), height: Math.round(height), 'font-family': FONT, 'class': 'tl ' + theme(),
      role: 'img', 'aria-label': TL.title });
    el('title', {}, svg, TL.title);
    var defs = el('defs', {}, svg);
    [['tl-arrow', pal.dep], ['tl-arrow-on', pal.accent]].forEach(function (m) {
      var mk = el('marker', { id: m[0], viewBox: '0 0 8 8', refX: 7, refY: 4, markerWidth: 8, markerHeight: 8, markerUnits: 'userSpaceOnUse', orient: 'auto' }, defs);
      el('path', { d: 'M0 0L8 4L0 8z', fill: m[1] }, mk);
    });
    if (!full) {
      var cp = el('clipPath', { id: 'tl-plot' }, defs);
      el('rect', { x: G, y: AXIS, width: Math.max(0, W - G), height: Math.max(0, H - AXIS) }, cp);
    }
    el('rect', { 'class': 'bg', width: Math.round(W), height: Math.round(height), fill: pal.bg }, svg);
    if (full) {
      el('text', { x: 20, y: 30, 'font-size': 18, 'font-weight': 700, fill: pal.ink }, svg, TL.title);
      el('text', { x: 20, y: 50, 'font-size': 12, fill: pal.muted }, svg,
        TL.subtitle || (fmt(FIRST) + ' – ' + fmt(LAST - 1) + ' · ' + list.length + ' items'));
    }

    var body = el('g', { transform: 'translate(0 ' + shift + ')' }, svg);
    L.boxes.forEach(function (b, n) {
      el('rect', { x: 0, y: b.y, width: Math.round(W), height: b.height, fill: n % 2 ? pal.band2 : pal.band, 'class': 'lane' }, body);
    });
    var plot = el('g', full ? {} : { 'clip-path': 'url(#tl-plot)' }, svg);
    var inner = el('g', { transform: 'translate(0 ' + shift + ')' }, plot);

    // grid lines span the lanes; their labels go in the axis drawn later
    var major = MAJOR[unit], ticks = [];
    var day = floorUnit(left, unit), stop = full ? right : right + 1;
    for (var guard = 0; day <= stop && guard < 4000; guard++) {
      var isMajor = !!major && floorUnit(day, major) === day;
      ticks.push([day, isMajor]);
      el('line', { x1: X(day), y1: top - AXIS, x2: X(day), y2: Math.max(bottom, H - shift), stroke: isMajor ? pal.major : pal.grid }, inner);
      day = nextUnit(day, unit);
    }
    PL.forEach(function (pl) {
      var p = pl[0], b = pl[1], color = lanesById[p.lane].color, x0 = X(p.start), x1 = X(p.end + 1);
      var g = el('g', Object.assign({ 'class': 'item phase' + (inChain(c, p.id) ? '' : ' dim') + (p.id === S.selected ? ' sel' : ''), 'data-id': p.id },
        full ? {} : ixItem(p)), inner);
      el('rect', { x: x0, y: b.y + 3, width: x1 - x0, height: b.height - 6, rx: 6, fill: color, 'fill-opacity': 0.12,
        stroke: color, 'stroke-opacity': p.id === S.selected ? 1 : 0.55, 'stroke-dasharray': '4 3', 'stroke-width': p.id === S.selected ? 2 : 1 }, g);
      el('text', { x: pl[2].x0, y: b.y + 15, 'font-size': 10, 'font-weight': 700, 'letter-spacing': 0.8, fill: color }, g, p.name.toUpperCase());
    });
    var deps = el('g', { 'class': 'deps', fill: 'none', stroke: pal.dep, 'stroke-width': 1.3 }, inner);
    list.forEach(function (item) {
      item.depends_on.forEach(function (d) {
        var a = L.placed[d], b = L.placed[item.id];
        if (!a || !b) return;
        if (full && depsHidden()) return;
        var on = edgeOn(c, d, item.id), path = pathOf(route(a, b, blocks)), wrap = deps;
        if (!full) {
          // the arrow and a wide invisible hit line hover and hide together
          wrap = el('g', { 'class': 'dep', 'data-ix-from': d, 'data-ix-to': item.id, 'data-ix-cat': 'deps',
            'data-ix-label': byId[item.id].name, 'data-ix-info': 'depends on ' + byId[d].name }, deps);
          el('path', { d: path, 'class': 'hit', stroke: 'transparent', 'stroke-width': 9 }, wrap);
        }
        el('path', { d: path, 'stroke-linejoin': 'round', 'class': on ? 'on' : c ? 'dim' : '',
          stroke: on ? pal.accent : null, 'stroke-width': on ? 2.2 : null,
          'marker-end': on ? 'url(#tl-arrow-on)' : 'url(#tl-arrow)', 'data-from': d, 'data-to': item.id }, wrap);
      });
    });
    Object.keys(L.placed).forEach(function (id) { drawItem(inner, L.placed[id], pal, c, G, full); });

    // lane labels on an opaque gutter; each lane is a collapsible group in the live view
    var gut = el('g', { transform: 'translate(0 ' + shift + ')', 'class': 'gutter' }, svg);
    el('rect', { x: 0, y: top, width: G - 8, height: Math.max(bottom, H - shift) - top, fill: pal.bg }, gut);
    L.boxes.forEach(function (b, n) {
      var lane = lanesById[b.id], room = G - 44, name = lane.name;
      if (textWidth(name, 13) > room) name = name.slice(0, Math.max(1, Math.floor(room / (CHAR * 13 / 12)) - 1)) + '…';
      var lg = full ? gut : el('g', { 'class': 'lane-label', 'data-lane': b.id, 'data-ix-group': laneGroup[b.id],
        'data-ix-label': lane.name }, gut);
      el('rect', { x: 0, y: b.y, width: G - 8, height: b.height, fill: n % 2 ? pal.band2 : pal.band }, lg);
      el('rect', { x: 16, y: b.y + 10, width: 4, height: b.height - 20, rx: 2, fill: lane.color }, lg);
      el('text', { x: 28, y: b.y + 24, 'font-size': 13, 'font-weight': 600, fill: pal.ink }, lg, name);
    });
    el('line', { x1: G - 8, y1: top, x2: G - 8, y2: Math.max(bottom, H - shift), stroke: pal.grid }, gut);

    // axis on top
    var axis = el('g', { 'class': 'axis', 'font-size': 11, fill: pal.muted }, svg);
    el('rect', { x: 0, y: head, width: Math.round(W), height: AXIS, fill: pal.bg }, axis);
    ticks.forEach(function (t) {
      el('line', { x1: X(t[0]), y1: t[1] ? head : head + 22, x2: X(t[0]), y2: top, stroke: t[1] ? pal.major : pal.grid }, axis);
      if (X(t[0]) >= G - 2 && t[0] < (full ? right : stop)) el('text', { x: X(t[0]) + 4, y: head + 37 }, axis, tickLabel(t[0], unit));
    });
    if (major) {
      var marks = [];
      for (var m = floorUnit(left, major), g2 = 0; m < (full ? right : stop) && g2 < 400; g2++, m = nextUnit(m, major)) marks.push(m);
      marks.forEach(function (mday, n) {
        var x = Math.max(X(mday), G), label = majorLabel(mday, major);
        var nx = n + 1 < marks.length ? X(marks[n + 1]) : W;
        if (nx - x >= textWidth(label) + 12)
          el('text', { x: x + 4, y: head + 16, 'font-size': 12, 'font-weight': 600, fill: pal.ink }, axis, label);
      });
    }
    el('rect', { x: 0, y: head, width: G - 8, height: AXIS, fill: pal.bg }, axis);
    el('line', { x1: 0, y1: top, x2: Math.round(W), y2: top, stroke: pal.major }, axis);

    var now = todayDay();
    if (now >= left && now < right) {
      var tx = X(now + 0.5);
      if (tx >= G) {
        var tg = el('g', { 'class': 'today' }, svg);
        el('line', { x1: tx, y1: head + 40, x2: tx, y2: full ? bottom : H, stroke: pal.today, 'stroke-width': 1.5, 'stroke-dasharray': '5 4' }, tg);
        el('rect', { x: tx - 22, y: head + 38, width: 44, height: 14, rx: 7, fill: pal.today }, tg);
        el('text', { x: tx, y: head + 48.5, 'font-size': 9.5, 'font-weight': 700, fill: '#ffffff', 'text-anchor': 'middle' }, tg, 'TODAY');
      }
    }
    if (full) legend(svg, pal, bottom);
    return { svg: svg, layout: L, width: W, height: height, X: X, G: G, shift: shift, phases: PL, blocks: blocks };
  }

  // data-ix-* for the helper: legend category (status), lane group, tooltip title and lines
  function ixItem(item) {
    var lines = [];
    if (item.point) lines.push(fmt(item.start));
    else lines.push(fmt(item.start) + ' → ' + fmt(item.end));
    if (item.owner) lines.push('Owner: ' + item.owner);
    lines.push(LABELS[item.status] + (item.point || !item.progress ? '' : ' · ' + item.progress + '%') + ' · ' + lanesById[item.lane].name);
    return { 'data-ix-node': item.id, 'data-ix-cat': item.status, 'data-ix-in': laneGroup[item.lane],
      'data-ix-label': item.name, 'data-ix-info': lines.join('\n') };
  }

  function drawItem(parent, p, pal, c, G, full) {
    var item = p.item, color = pal[item.status], sel = item.id === S.selected;
    var g = el('g', Object.assign({ 'class': 'item ' + item.kind + ' st-' + item.status + (inChain(c, item.id) ? '' : ' dim') + (sel ? ' sel' : ''),
      'data-id': item.id }, full ? {} : ixItem(item)), parent);
    el('title', {}, g, item.name);
    var cx = (p.x0 + p.x1) / 2, cy = p.y;
    if (sel) el('rect', { x: p.x0 - 5, y: cy - BAR / 2 - 5, width: Math.max(26, p.x1 - p.x0 + 10), height: BAR + 10, rx: 8,
      fill: 'none', stroke: pal.accent, 'stroke-width': 2, 'class': 'halo' }, g);
    if (item.kind === 'milestone') {
      el('path', { d: 'M' + cx + ' ' + (cy - 8) + 'L' + (cx + 8) + ' ' + cy + 'L' + cx + ' ' + (cy + 8) + 'L' + (cx - 8) + ' ' + cy + 'Z',
        fill: color, stroke: pal.bg, 'stroke-width': 1.5 }, g);
      el('text', { x: labelX(p, G), y: cy + 4, 'font-size': 12, fill: pal.ink }, g, item.name);
      return;
    }
    if (item.kind === 'release') {
      el('line', { x1: cx, y1: cy - 10, x2: cx, y2: cy + 10, stroke: color, 'stroke-width': 2 }, g);
      el('path', { d: 'M' + cx + ' ' + (cy - 10) + 'H' + (cx + 11) + 'L' + (cx + 8) + ' ' + (cy - 5.5) + 'L' + (cx + 11) + ' ' + (cy - 1) + 'H' + cx + 'Z', fill: color }, g);
      el('circle', { cx: cx, cy: cy + 10, r: 2.2, fill: color }, g);
      el('text', { x: labelX(p, G), y: cy + 4, 'font-size': 12, 'font-weight': 600, fill: pal.ink }, g, item.name);
      return;
    }
    var w = Math.max(2, p.x1 - p.x0), y = cy - BAR / 2;
    el('rect', { x: p.x0, y: y, width: w, height: BAR, rx: 5, fill: color, 'fill-opacity': 0.16, stroke: color, 'stroke-width': 1.4,
      'stroke-dasharray': item.status === 'blocked' ? '4 3' : null, 'class': 'bar' }, g);
    if (item.progress > 0) el('rect', { x: p.x0, y: y, width: w * item.progress / 100, height: BAR, rx: 5, fill: color, 'fill-opacity': 0.5, 'class': 'progress' }, g);
    if (w > 14) el('rect', { x: p.x0 + 3, y: y + 4, width: 3, height: BAR - 8, rx: 1.5, fill: lanesById[item.lane].color }, g);
    el('text', { x: labelX(p, G), y: cy + 4, 'font-size': 12, 'font-weight': p.inside ? 600 : null, fill: pal.ink }, g, item.name);
  }

  function legend(svg, pal, bottom) {
    var y = bottom + 26, x = 20, g = el('g', { 'class': 'legend', 'font-size': 11, fill: pal.muted }, svg);
    Object.keys(LABELS).forEach(function (s) {
      el('rect', { x: x, y: y - 9, width: 18, height: 10, rx: 3, fill: pal[s], 'fill-opacity': 0.35, stroke: pal[s],
        'stroke-dasharray': s === 'blocked' ? '3 2' : null }, g);
      el('text', { x: x + 24, y: y }, g, LABELS[s]);
      x += 34 + textWidth(LABELS[s], 11);
    });
    x += 10;
    var m = pal.muted;
    el('rect', { x: x, y: y - 10, width: 22, height: 12, rx: 3, fill: m, 'fill-opacity': 0.15, stroke: m, 'stroke-dasharray': '3 2' }, g);
    el('text', { x: x + 28, y: y }, g, 'Phase'); x += 74;
    el('path', { d: 'M' + (x + 6) + ' ' + (y - 10) + 'L' + (x + 12) + ' ' + (y - 4) + 'L' + (x + 6) + ' ' + (y + 2) + 'L' + x + ' ' + (y - 4) + 'Z', fill: m }, g);
    el('text', { x: x + 18, y: y }, g, 'Milestone'); x += 86;
    el('line', { x1: x + 1, y1: y - 11, x2: x + 1, y2: y + 3, stroke: m, 'stroke-width': 2 }, g);
    el('path', { d: 'M' + (x + 1) + ' ' + (y - 11) + 'h9l-2.5 3.5l2.5 3.5h-9z', fill: m }, g);
    el('text', { x: x + 16, y: y }, g, 'Release'); x += 76;
    el('line', { x1: x, y1: y - 4, x2: x + 22, y2: y - 4, stroke: pal.dep, 'stroke-width': 1.3, 'marker-end': 'url(#tl-arrow)' }, g);
    el('text', { x: x + 30, y: y }, g, 'Depends on'); x += 108;
    el('line', { x1: x + 6, y1: y - 12, x2: x + 6, y2: y + 4, stroke: pal.today, 'stroke-width': 1.5, 'stroke-dasharray': '4 3' }, g);
    el('text', { x: x + 14, y: y }, g, 'Today');
  }

  var last = null, queued = false, drawnSig = '';
  function render() {
    queued = false;
    drawnSig = ixSig();
    var out = draw();
    last = out;
    stage.replaceChildren(out.svg);
    var unit = tickUnit(S.ppd);
    document.querySelectorAll('[data-level]').forEach(function (b) {
      b.setAttribute('aria-pressed', String(b.getAttribute('data-level') === unit));
    });
    if (ix) {
      ix.refresh();
      placeFolds(out);
      ix.showZoom(S.ppd / fitPpd());
    }
  }
  function schedule() { if (!queued) { queued = true; window.requestAnimationFrame(render); } }
  // the helper puts a lane's fold at the top right of its gutter label; sit it under the name
  function placeFolds(out) {
    out.layout.boxes.forEach(function (b) {
      var fold = stage.querySelector('.ix-fold[data-ix-fold="' + laneGroup[b.id] + '"]');
      if (fold) fold.setAttribute('transform', 'translate(28,' + (b.y + 27) + ')');
    });
  }

  // ---- view: fit, zoom, pan, now --------------------------------------------------------------------
  function plotWidth() { return Math.max(40, view.clientWidth - gutter() - 16); }
  function fitPpd() {
    var span = Math.max(1, LAST - FIRST), pad = Math.max(1, span * 0.03), reserve = 0;
    // leave room for the names of milestones and releases near the end
    items.forEach(function (i) {
      if (i.point && i.end >= LAST - span * 0.2) reserve = Math.max(reserve, 16 + textWidth(i.name));
    });
    reserve = Math.min(reserve, plotWidth() * 0.35);
    return Math.min(MAX_PPD, Math.max(MIN_PPD, (plotWidth() - reserve) / (span + 2 * pad)));
  }
  function fit() {
    var span = Math.max(1, LAST - FIRST), pad = Math.max(1, span * 0.03);
    S.ppd = fitPpd();
    S.t0 = FIRST - pad; S.sy = 0; S.fitted = true;
    render();
  }
  /* now: draw at once (buttons, keys); otherwise on the next frame (wheel, pinch) */
  function zoomTo(ppd, px, now) {
    var G = gutter(), anchor = px === undefined || px === null ? G + plotWidth() / 2 : Math.max(G, px);
    var day = S.t0 + (anchor - G) / S.ppd;
    S.ppd = Math.min(MAX_PPD, Math.max(MIN_PPD, ppd));
    S.t0 = day - (anchor - G) / S.ppd;
    S.fitted = false;
    clampPan();
    if (now) render(); else schedule();
  }
  function clampPan() {
    var days = plotWidth() / S.ppd;
    S.t0 = Math.max(FIRST - days * 0.75, Math.min(S.t0, LAST - days * 0.25));
  }
  function panBy(dx, dy) { S.t0 -= dx / S.ppd; S.sy -= dy; S.fitted = false; clampPan(); schedule(); }
  function goNow() {
    S.t0 = todayDay() + 0.5 - plotWidth() / 2 / S.ppd;
    S.fitted = false;
    render();
  }

  // ---- detail card ----------------------------------------------------------------------------------
  function h(tag, text, cls) { var n = document.createElement(tag); if (text !== undefined) n.textContent = text; if (cls) n.className = cls; return n; }
  function openLink(url) {
    if (!/^https:\/\/[^\s"'<>]+$/.test(url || '')) return;
    if (window.parent !== window) {
      window.parent.postMessage({ type: 'uml-mcp/open-link', url: url }, '*');
      if (UmlInteract.bridged) return;
    }
    window.open(url, '_blank', 'noopener,noreferrer');
  }
  function itemList(title, ids) {
    var box = document.createDocumentFragment();
    if (!ids.length) return box;
    box.appendChild(h('dt', title));
    var dd = h('dd'), ul = h('ul', undefined, 'links');
    ids.forEach(function (id) {
      var li = h('li'), b = h('button', byId[id].name);
      b.type = 'button'; b.className = 's-' + byId[id].status;
      b.addEventListener('click', function () { select(id, true); });
      li.appendChild(b); ul.appendChild(li);
    });
    dd.appendChild(ul); box.appendChild(dd);
    return box;
  }
  function select(id, reveal) {
    var item = byId[id];
    if (!item) return;
    if (!visible(item)) { S.lane = ''; S.owner = ''; S.status = ''; syncFilters(); }
    // bring back a status or lane the reader hid, so the selection is on screen
    if (ix && ix.hiddenCats.has(item.status)) ix.setCat(item.status, true);
    if (ix && ix.collapsed.has(laneGroup[item.lane])) ix.setCollapsed(laneGroup[item.lane], false);
    S.selected = id;
    var lane = lanesById[item.lane];
    var close = h('button', '×', 'close'); close.type = 'button'; close.setAttribute('aria-label', 'Close');
    close.addEventListener('click', clear);
    var kicker = h('div', item.kind + ' · ' + lane.name, 'kicker');
    var chips = h('div', undefined, 'chips');
    chips.appendChild(h('span', LABELS[item.status], 'chip s-' + item.status));
    var dl = h('dl');
    function row(k, v) { dl.appendChild(h('dt', k)); dl.appendChild(h('dd', v)); }
    if (item.point) row('Date', fmt(item.start));
    else {
      row('Dates', fmt(item.start) + ' → ' + fmt(item.end));
      var days = item.end - item.start + 1, weeks = days / 7;
      row('Duration', days + (days === 1 ? ' day' : ' days') + (days >= 14 ? ' (' + (Math.round(weeks * 10) / 10) + ' weeks)' : ''));
    }
    if (item.owner) row('Owner', item.owner);
    if (!item.point) {
      dl.appendChild(h('dt', 'Progress'));
      var dd = h('dd', undefined, 'progress-row'), bar = document.createElement('progress');
      bar.max = 100; bar.value = item.progress; bar.setAttribute('aria-label', 'Progress');
      dd.appendChild(bar); dd.appendChild(h('span', item.progress + '%')); dl.appendChild(dd);
    }
    dl.appendChild(itemList('Depends on', item.depends_on));
    dl.appendChild(itemList('Blocks', dependents[id]));
    var c = chain(), up = Object.keys(c.up).length, down = Object.keys(c.down).length;
    if (up || down) row('Chain', up + ' upstream · ' + down + ' downstream');
    card.replaceChildren(close, kicker, h('h2', item.name), chips, dl);
    if (item.note) card.appendChild(h('p', item.note, 'note'));
    if (item.link) {
      var open = h('button', 'Open link', 'primary'); open.type = 'button'; open.id = 'open-link';
      open.addEventListener('click', function () { openLink(item.link); });
      card.appendChild(open);
    }
    card.hidden = false;
    if (reveal) revealItem(item);
    render();
  }
  function revealItem(item) {
    var a = item.start, b = item.end + 1, days = plotWidth() / S.ppd;
    if (b - a > days) S.ppd = Math.max(MIN_PPD, plotWidth() / ((b - a) * 1.2));
    days = plotWidth() / S.ppd;
    if (a < S.t0 || b > S.t0 + days) { S.t0 = (a + b) / 2 - days / 2; S.fitted = false; }
  }
  function clear() { S.selected = null; card.hidden = true; card.replaceChildren(); render(); }

  // ---- pointer: pan, pinch, click, wheel (the time scale is this page's own engine) ---------------
  // a click on a phase's open body selects it (the band only takes the pointer at its edge,
  // so hovering inside a phase reaches the items and the lane)
  function phaseAt(clientX, clientY) {
    if (!last) return null;
    var r = view.getBoundingClientRect(), x = clientX - r.left, y = clientY - r.top;
    if (x < last.G || y < AXIS) return null;
    var hit = null;
    last.phases.forEach(function (pl) {
      var p = pl[0], b = pl[1];
      if (ixHidden(p)) return;
      if (x >= last.X(p.start) && x <= last.X(p.end + 1) && y - last.shift >= b.y + 3 && y - last.shift <= b.y + b.height - 3) hit = p.id;
    });
    return hit;
  }
  var pointers = {}, moved = 0, pinch = null;
  view.addEventListener('pointerdown', function (e) {
    if (card.contains(e.target) || (e.target.closest && e.target.closest('.ix-ui'))) return;
    view.setPointerCapture(e.pointerId);
    pointers[e.pointerId] = [e.clientX, e.clientY];
    var ids = Object.keys(pointers);
    if (ids.length === 2) {
      var p = pointers[ids[0]], q = pointers[ids[1]];
      pinch = { d: Math.hypot(p[0] - q[0], p[1] - q[1]), ppd: S.ppd };
    } else { moved = 0; view.classList.add('drag'); }
  });
  view.addEventListener('pointermove', function (e) {
    var prev = pointers[e.pointerId];
    if (!prev) return;
    pointers[e.pointerId] = [e.clientX, e.clientY];
    var ids = Object.keys(pointers);
    if (pinch && ids.length === 2) {
      var p = pointers[ids[0]], q = pointers[ids[1]], r = view.getBoundingClientRect();
      var d = Math.hypot(p[0] - q[0], p[1] - q[1]);
      moved += 10;
      zoomTo(pinch.ppd * d / Math.max(1, pinch.d), (p[0] + q[0]) / 2 - r.left);
      e.stopImmediatePropagation();
      return;
    }
    var dx = e.clientX - prev[0], dy = e.clientY - prev[1];
    moved += Math.abs(dx) + Math.abs(dy);
    if (moved > 4) {
      // no hover tooltip while dragging
      if (ix) ix.clearHover();
      e.stopImmediatePropagation();
      panBy(dx, dy);
    }
  });
  function up(e) {
    var was = pointers[e.pointerId];
    delete pointers[e.pointerId];
    if (Object.keys(pointers).length < 2) pinch = null;
    view.classList.remove('drag');
    if (!was || moved > 4 || e.type === 'pointercancel') return;
    var hit = e.target && e.target.closest ? e.target.closest('.item') : null;
    if (!hit) { var under = document.elementFromPoint(e.clientX, e.clientY); hit = under && under.closest ? under.closest('.item') : null; }
    var id = hit ? hit.getAttribute('data-id') : phaseAt(e.clientX, e.clientY);
    if (id) select(id, false); else if (S.selected) clear();
  }
  view.addEventListener('pointerup', up);
  view.addEventListener('pointercancel', up);
  view.addEventListener('wheel', function (e) {
    if (e.target.closest && e.target.closest('#card')) return;
    e.preventDefault();
    var r = view.getBoundingClientRect();
    if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) { panBy(-(e.deltaX || e.deltaY), 0); return; }
    zoomTo(S.ppd * Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015)), e.clientX - r.left);
  }, { passive: false });
  // + - 0 and Esc come from the helper; arrows pan in time and through the lanes
  document.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.target && /^(SELECT|INPUT|TEXTAREA)$/.test(e.target.tagName)) return;
    if (e.key === 'ArrowLeft') panBy(80, 0);
    else if (e.key === 'ArrowRight') panBy(-80, 0);
    else if (e.key === 'ArrowUp') panBy(0, 60);
    else if (e.key === 'ArrowDown') panBy(0, -60);
    else return;
    e.preventDefault();
  });

  // ---- toolbar ------------------------------------------------------------------------------------------
  document.querySelectorAll('[data-level]').forEach(function (b) {
    b.addEventListener('click', function () { zoomTo(LEVELS[b.getAttribute('data-level')], undefined, true); });
  });
  document.getElementById('now').addEventListener('click', goNow);
  var themeBtn = document.getElementById('theme');
  function themeLabel() { themeBtn.textContent = theme() === 'dark' ? 'Light' : 'Dark'; }
  var CATS = Object.keys(LABELS).map(function (k) { return { key: k, label: LABELS[k] }; })
    .concat([{ key: 'deps', label: 'Dependency arrows' }]);
  function catColors() {
    var pal = PALETTES[theme()];
    CATS.forEach(function (c) { c.color = c.key === 'deps' ? pal.dep : pal[c.key]; });
  }
  themeBtn.addEventListener('click', function () {
    root.setAttribute('data-theme', theme() === 'dark' ? 'light' : 'dark');
    root.setAttribute('data-auto', '0');
    themeLabel(); catColors(); render();
  });
  var filters = { lane: document.getElementById('f-lane'), owner: document.getElementById('f-owner'), status: document.getElementById('f-status') };
  function syncFilters() { Object.keys(filters).forEach(function (k) { filters[k].value = S[k]; }); }
  Object.keys(filters).forEach(function (k) {
    filters[k].addEventListener('change', function () {
      S[k] = filters[k].value;
      if (S.selected && !visible(byId[S.selected])) { S.selected = null; card.hidden = true; }
      S.sy = 0;
      render();
    });
  });

  // ---- exports: the whole timeline (title, axis, every lane, legend) at the current zoom ----------
  function svgText() {
    var out = draw({ full: true });
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + new XMLSerializer().serializeToString(out.svg);
  }

  // ---- the shared controls --------------------------------------------------------------------------------
  var pendingSelect = null;
  render();
  catColors();
  ix = UmlInteract.create({
    main: view,
    content: function () { return stage.querySelector('svg'); },
    toolbar: document.querySelector('.toolbar'),
    name: TL.title || 'timeline',
    cats: CATS,
    catsTitle: 'Status and arrows',
    groupsTitle: 'Lanes',
    engine: {
      zoomBy: function (f, px) { zoomTo(S.ppd * f, px, true); },
      fit: fit,
      reset: fit,
      scale: function () { return S.ppd / fitPpd(); },
      saveView: function () { return { ppd: S.ppd, t0: S.t0, sy: S.sy, fitted: !!S.fitted }; },
      loadView: function (v) {
        if (!v || v.fitted) { S.fitted = true; return; }
        S.ppd = Math.min(MAX_PPD, Math.max(MIN_PPD, +v.ppd || S.ppd));
        S.t0 = isFinite(+v.t0) ? +v.t0 : S.t0;
        S.sy = Math.max(0, +v.sy || 0);
        S.fitted = false;
      }
    },
    svgText: svgText,
    save: function () { return { lane: S.lane, owner: S.owner, status: S.status, selected: S.selected }; },
    restore: function (extra) {
      if (!extra) return;
      ['lane', 'owner', 'status'].forEach(function (k) {
        var v = String(extra[k] || '');
        if ([].some.call(filters[k].options, function (o) { return o.value === v; })) S[k] = v;
      });
      syncFilters();
      if (extra.selected && byId[extra.selected]) pendingSelect = extra.selected;
    },
    // a hidden status or a collapsed lane re-packs the rows, so redraw when they change
    onChange: function () { if (ix && ixSig() !== drawnSig) render(); },
    onReset: function () {
      S.lane = ''; S.owner = ''; S.status = ''; syncFilters();
      S.selected = null; card.hidden = true; card.replaceChildren();
    },
    onEscape: function () { if (S.selected) clear(); },
    // the lanes of the lit items stay lit too
    onHover: function () {
      stage.querySelectorAll('[data-ix-node].ix-rel').forEach(function (n) {
        var lane = stage.querySelector('[data-ix-group="' + n.getAttribute('data-ix-in') + '"]');
        if (lane) lane.classList.add('ix-rel');
      });
    }
  });
  document.querySelectorAll('footer .chip[data-status]').forEach(function (chip) {
    ix.bindLegend(chip, chip.getAttribute('data-status'));
  });
  themeLabel();
  catColors();
  if (S.fitted) fit(); else render();
  if (pendingSelect) select(pendingSelect, false);

  var lastW = view.clientWidth;
  window.addEventListener('resize', function () {
    if (Math.abs(view.clientWidth - lastW) > 1 && !S.selected && S.fitted) fit(); else schedule();
    lastW = view.clientWidth;
  });
  document.body.setAttribute('data-ready', '1');

  window.__timeline = {
    state: S, select: select, clear: clear, fit: fit, zoomTo: zoomTo, goNow: goNow, panBy: panBy,
    draw: draw, svgText: svgText, htmlText: function () { return ix.htmlText(); }, levels: LEVELS,
    tickUnit: tickUnit, today: todayDay, ix: ix, route: route, labelBox: labelBox, markBox: markBox,
    get last() { return last; },
    /* every label, mark and arrow segment of the current drawing, in drawing coordinates */
    geometry: function (full) {
      var out = full ? draw({ full: true }) : last, L = out.layout, g = { labels: [], marks: [], arrows: [] };
      Object.keys(L.placed).forEach(function (id) {
        var p = L.placed[id];
        if (ixHidden(p.item)) return;
        g.marks.push(markBox(p));
        g.labels.push(labelBox(p, out.G));
      });
      out.phases.forEach(function (pl) { if (!ixHidden(pl[0])) g.labels.push(pl[2]); });
      items.forEach(function (item) {
        item.depends_on.forEach(function (d) {
          var a = L.placed[d], b = L.placed[item.id];
          if (!a || !b || ixHidden(a.item) || ixHidden(b.item)) return;
          g.arrows.push({ from: d, to: item.id, points: route(a, b, out.blocks) });
        });
      });
      return g;
    }
  };
})();
