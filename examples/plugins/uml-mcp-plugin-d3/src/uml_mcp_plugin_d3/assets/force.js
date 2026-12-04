/* Interactive force-directed graph.
 *
 * The SVG is drawn by the server at the positions its own layout settled on. This binds
 * D3 to it: the real d3-force simulation (starting from those positions, so nothing
 * jumps), and draggable, pinnable nodes. Link labels are placed clear of circles, captions,
 * other links and other labels (UmlLabels). Zoom, pan, hiding groups, the tooltip and the
 * exports come from UmlViewer and the shared helper. Text is only ever set with
 * textContent, never as markup.
 */
(function () {
  'use strict';

  var data = JSON.parse(document.getElementById('spec').textContent);
  var svg = d3.select('#graph');
  var vp = svg.select('g.viewport');

  var nodes = data.nodes.map(function (n) {
    var copy = Object.assign({}, n);
    copy.ix = n.x; copy.iy = n.y;
    // circles keep apart, and so do their labels
    copy.cr = Math.max(n.r + 8, n.label.length * 2.8);
    if (n.fixed) { copy.fx = n.x; copy.fy = n.y; }  // pinned when the page was exported
    return copy;
  });
  var byId = {};
  nodes.forEach(function (n) { byId[n.id] = n; });
  var links = data.links.map(function (l) {
    return { source: l.source, target: l.target, value: l.value, label: l.label };
  });

  var nodeSel = vp.selectAll('g.node');
  nodeSel.each(function () { d3.select(this).datum(byId[this.getAttribute('data-id')]); });
  nodeSel.classed('pinned', function (d) { return d.fx !== undefined && d.fx !== null; });
  // the opaque mask under each node keeps links from showing through its tinted fill
  var circles = [nodeSel.select('circle.f-mask'), nodeSel.select('circle.f-node')];
  var captions = nodeSel.select('text.t-flabel');
  var icons = nodeSel.select('g.f-icon');
  var linkSel = vp.selectAll('line.f-link');
  var labelNodes = vp.selectAll('g.link-labels text').nodes();
  // the label element of each link (the server writes one per labelled link, in order)
  var labelOf = [], next = 0;
  links.forEach(function (l, i) { labelOf[i] = l.label ? labelNodes[next++] || null : null; });

  var cx = d3.mean(nodes, function (n) { return n.x; });
  var cy = d3.mean(nodes, function (n) { return n.y; });

  var sim = d3.forceSimulation(nodes)
    .force('link', d3.forceLink(links).id(function (d) { return d.id; }).distance(data.distance))
    .force('charge', d3.forceManyBody().strength(data.charge))
    .force('center', d3.forceCenter(cx, cy))
    .force('collide', d3.forceCollide(function (d) { return d.cr; }))
    .alpha(0.3)
    .alphaDecay(0.04)
    .on('tick', ticked)
    .on('end', function () { placeLabels(true); document.body.setAttribute('data-sim', 'settled'); });

  // ------------------------------------------------------------- link labels
  function textWidth(el, fallback) {
    var w = 0;
    try { w = el.getComputedTextLength(); } catch (err) { w = 0; }
    return w || fallback;
  }
  var indexOf = {};
  nodes.forEach(function (n, i) { indexOf[n.id] = i; });
  var capWidth = nodes.map(function () { return 0; });
  captions.each(function (d) { capWidth[indexOf[d.id]] = textWidth(this, d.label.length * 6.6); });
  var labelInput = links.map(function (l, i) {
    var a = typeof l.source === 'object' ? l.source.id : l.source;
    var b = typeof l.target === 'object' ? l.target.id : l.target;
    return { a: indexOf[a], b: indexOf[b], w: labelOf[i] ? textWidth(labelOf[i], l.label.length * 6) : 0 };
  });
  var labelled = labelInput.filter(function (k) { return k.w; }).length;
  // a full placement is quadratic: on big graphs it runs every few ticks, labels follow
  // their links in between
  var every = Math.max(1, Math.ceil(labelled * (nodes.length + links.length) / 20000));
  var spots = null, ticks = 0;
  function placeLabels(full) {
    if (!labelled) return;
    var at = nodes.map(function (n, i) { return { x: n.x, y: n.y, r: n.r, cw: capWidth[i] }; });
    if (full || !spots) spots = UmlLabels.place(at, labelInput);
    else spots = spots.map(function (s, i) { return s && UmlLabels.follow(at, labelInput[i], s); });
    spots.forEach(function (s, i) {
      if (!s || !labelOf[i]) return;
      labelOf[i].setAttribute('x', s[0]);
      labelOf[i].setAttribute('y', s[1] + 3.5);
    });
  }

  function ticked() {
    circles.forEach(function (c) {
      c.attr('cx', function (d) { return d.x; }).attr('cy', function (d) { return d.y; });
    });
    captions.attr('x', function (d) { return d.x; }).attr('y', function (d) { return d.y + d.r + 14; });
    icons.attr('transform', function (d) { return 'translate(' + d.x + ' ' + d.y + ')'; });
    linkSel.each(function (d, i) {
      var l = links[i], a = l.source, b = l.target;
      if (typeof a !== 'object') return;
      var dx = b.x - a.x, dy = b.y - a.y, dist = Math.hypot(dx, dy) || 1;
      var trim = b.r + (data.directed ? 3 : 0);
      d3.select(this)
        .attr('x1', a.x).attr('y1', a.y)
        .attr('x2', b.x - dx / dist * trim).attr('y2', b.y - dy / dist * trim);
    });
    ticks += 1;
    placeLabels(ticks % every === 0);
  }

  var paused = false;
  var viewer = UmlViewer.init({
    svg: svg, vp: vp, extent: [0.1, 8], title: data.title, name: 'graph',
    // the spec as it is now: where every node is, and which ones are pinned
    snapshot: function () {
      var spec = JSON.parse(JSON.stringify(data));
      spec.nodes.forEach(function (n) {
        var live = byId[n.id];
        n.x = Math.round(live.x * 10) / 10;
        n.y = Math.round(live.y * 10) / 10;
        n.fixed = live.fx !== undefined && live.fx !== null;
      });
      return spec;
    },
    onReset: function () {
      nodes.forEach(function (n) { n.x = n.ix; n.y = n.iy; n.vx = 0; n.vy = 0; n.fx = null; n.fy = null; });
      nodeSel.classed('pinned', false);
      sim.alpha(0.5).restart();
    },
    onEscape: function () { nodeSel.classed('selected', false); }
  });

  // --------------------------------------------------------- move and pin
  nodeSel.call(d3.drag()
    .on('start', function (event, d) {
      if (!event.active) sim.alphaTarget(0.25).restart();
      d.fx = d.x; d.fy = d.y;
      d3.select(this).classed('dragging', true);
      viewer.dragging(true);
    })
    .on('drag', function (event, d) { d.fx = event.x; d.fy = event.y; })
    .on('end', function (event, d) {
      if (!event.active) sim.alphaTarget(0);
      d3.select(this).classed('dragging', false).classed('pinned', true);
      viewer.dragging(false);
    }));
  nodeSel.on('dblclick', function (event, d) {
    d.fx = null; d.fy = null;
    d3.select(this).classed('pinned', false);
    sim.alpha(0.3).restart();
    event.stopPropagation();
  });

  // ------------------------------------------------------------------ hover
  // a hovered node's links light up; the helper adds the tooltip (data-ix-label/info)
  nodeSel
    .on('mouseenter', function (event, n) {
      var near = {}; near[n.id] = true;
      linkSel.each(function (d, i) {
        var l = links[i], a = l.source.id || l.source, b = l.target.id || l.target;
        var on = a === n.id || b === n.id;
        d3.select(this).classed('on', on);
        if (on) { near[a] = true; near[b] = true; }
      });
      nodeSel.classed('on', function (d) { return !!near[d.id]; });
      svg.classed('hl', true);
    })
    .on('mouseleave', function () {
      svg.classed('hl', false);
      vp.selectAll('.on').classed('on', false);
    });

  viewer.button('pause', function () {
    paused = !paused;
    if (paused) sim.stop(); else sim.alpha(0.3).restart();
    this.textContent = paused ? 'Resume' : 'Pause';
  });

  // ------------------------------------------------------- detail card
  function neighbours(id) {
    var out = [], inn = [];
    links.forEach(function (l) {
      var a = l.source.id || l.source, b = l.target.id || l.target;
      if (a === id) out.push({id: b, label: (data.directed ? '→ ' : '') + byId[b].label, via: l.label});
      else if (b === id) inn.push({id: a, label: (data.directed ? '← ' : '') + byId[a].label, via: l.label});
    });
    return data.directed
      ? [{heading: 'Links to', items: out}, {heading: 'Linked from', items: inn}]
      : [{heading: 'Connected to', items: out.concat(inn)}];
  }
  function showNode(id) {
    var n = byId[id];
    nodeSel.classed('selected', function (d) { return d.id === id; });
    viewer.showDetails({
      kind: n.group || 'node', title: n.label, sub: n.sub, note: n.note, docs: n.docs,
      color: getComputedStyle(nodeSel.filter(function (d) { return d.id === id; }).select('circle.f-node').node()).stroke,
      links: neighbours(id)
    }, function (other) {
      var o = byId[other];
      viewer.fitTo({x: o.x - 160, y: o.y - 120, width: 320, height: 240});
      showNode(other);
    });
  }
  nodeSel.on('click', function (event, d) {
    if (event.defaultPrevented) return;  // the end of a drag
    event.stopPropagation(); showNode(d.id);
  });
  svg.on('click', function () { nodeSel.classed('selected', false); viewer.hideDetails(); });

  placeLabels(true);
  viewer.start(false);  // the helper's controls and any saved state
  document.body.setAttribute('data-ready', 'force');
})();
