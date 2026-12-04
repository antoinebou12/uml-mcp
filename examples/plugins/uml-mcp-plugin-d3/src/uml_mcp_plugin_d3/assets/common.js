/* Behaviour shared by the D3 pages: d3.zoom, fit, theme, flow, the detail card, and the
 * pictures and page the shared helper (UmlInteract) exports.
 *
 * The helper supplies the zoom buttons, Fit, Reset, Show (legend toggles and containers),
 * Screenshot, the Export menu, the keys, the hover tooltip and the MCP App viewer bridge;
 * d3.zoom stays the pan/zoom engine behind it. Text is only ever set with textContent,
 * never as markup. Exports are built from the live document, so they carry the current
 * state (moved boxes, re-routed arrows, pinned nodes, the theme, what is hidden) and open
 * exactly as they were left.
 */
var UmlViewer = (function () {
  'use strict';

  var SVG_NS = 'http://www.w3.org/2000/svg';
  // inside the MCP App viewer (or any frame) the page drops its own title bar
  if (window.self !== window.top) document.documentElement.setAttribute('data-embedded', '');

  function escapeJson(text) {
    // same escaping the server uses, so the data block can never close its own script element
    return text.replace(/</g, '\\u003c').replace(/>/g, '\\u003e').replace(/&/g, '\\u0026');
  }

  /* Open a documentation link: inside the MCP App the viewer asks the host
   * (ui/open-link), because a sandboxed frame cannot open windows itself. */
  function openLink(url) {
    if (!/^https:\/\/[^\s"'<>]+$/.test(url || '')) return;
    if (window.parent !== window) {
      window.parent.postMessage({type: 'uml-mcp/open-link', url: url}, '*');
      if (UmlInteract.bridged) return;
    }
    window.open(url, '_blank', 'noopener,noreferrer');
  }

  // dark when the page was told so, or when it follows the system and the system is dark
  function isDark() {
    var cl = document.documentElement.classList;
    if (cl.contains('dark')) return true;
    return cl.contains('auto') && window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
  }

  function setTheme(svgEl, next) {
    [document.documentElement, svgEl].forEach(function (el) {
      el.classList.remove('light', 'dark', 'auto');
      el.classList.add(next);
    });
  }

  function reducedMotion() {
    return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  // the helper's transient classes; what is hidden is re-applied from the saved state
  var IX_CLASSES = ['ix-hidden', 'ix-collapsed', 'ix-hover', 'ix-rel', 'ix-hovering', 'ix-legend-item'];

  // A copy without the transient state (zoom, hover, drag, selection, the helper's buttons).
  function cleanClone(root, keepView) {
    var clone = root.cloneNode(true);
    if (!keepView) {
      var viewport = clone.querySelector ? clone.querySelector('g.viewport') : null;
      if (viewport) viewport.removeAttribute('transform');
      var dots = clone.querySelector ? clone.querySelector('pattern#dots') : null;
      if (dots) dots.removeAttribute('patternTransform');
    }
    if (clone.classList) clone.classList.remove('hl', 'flow', 'selected', 'dragging');
    clone.querySelectorAll('.on, .dragging, .hl, .flow, .selected').forEach(function (el) {
      el.classList.remove('on', 'dragging', 'hl', 'flow', 'selected');
    });
    clone.querySelectorAll('.connection-overlay, .ix-ui').forEach(function (el) { el.remove(); });
    clone.querySelectorAll('g[aria-pressed]').forEach(function (el) { el.setAttribute('aria-pressed', 'false'); });
    // inline style attributes are not allowed by the page's Content-Security-Policy
    clone.querySelectorAll('[style]').forEach(function (el) { el.removeAttribute('style'); });
    if (clone.removeAttribute) clone.removeAttribute('style');
    return clone;
  }

  function stripIx(clone) {
    [clone].concat(Array.from(clone.querySelectorAll('[class]'))).forEach(function (el) {
      if (el.classList) IX_CLASSES.forEach(function (c) { el.classList.remove(c); });
    });
  }

  // The canvas that shows everything: the drawn area, grown to take in boxes that were
  // dragged past its edge (they would be clipped, or off-screen when the file is opened).
  function canvasBox(svg, vp) {
    var content = vp.node().getBBox();
    var vb = svg.node().viewBox.baseVal;
    var pad = 40;
    var x1 = Math.min(vb.x, content.x - pad), y1 = Math.min(vb.y, content.y - pad);
    var x2 = Math.max(vb.x + vb.width, content.x + content.width + pad);
    var y2 = Math.max(vb.y + vb.height, content.y + content.height + pad);
    return [x1, y1, x2 - x1, y2 - y1];
  }

  function setCanvas(svgEl, box, size) {
    svgEl.setAttribute('viewBox', box.join(' '));
    if (size) {
      svgEl.setAttribute('width', size[0]);
      svgEl.setAttribute('height', size[1]);
    }
    ['rect.bg', 'rect.dotfill'].forEach(function (selector) {
      var rect = svgEl.querySelector(selector);
      if (rect) {
        rect.setAttribute('x', box[0]); rect.setAttribute('y', box[1]);
        rect.setAttribute('width', box[2]); rect.setAttribute('height', box[3]);
      }
    });
  }

  /* A standalone SVG: the stylesheet travels inside it, the theme is the one on screen and
   * hidden items are left out. With keepView the zoom stays and ``size`` is the pixel size
   * of the picture (the Screenshot); otherwise it is the whole drawing, unzoomed. */
  function svgText(svg, box, keepView, size) {
    var clone = cleanClone(svg, keepView);
    clone.querySelectorAll('.ix-hidden').forEach(function (el) { el.remove(); });
    stripIx(clone);
    clone.setAttribute('role', 'img');
    setCanvas(clone, box, size || [box[2], box[3]]);
    var css = document.getElementById('diagram-css');
    if (css) {
      var style = document.createElementNS(SVG_NS, 'style');
      var exportCss = document.getElementById('svg-export-css');
      style.textContent = exportCss ? JSON.parse(exportCss.textContent)[isDark() ? 'dark' : 'light'] : css.textContent;
      clone.insertBefore(style, clone.querySelector('defs'));
    }
    clone.classList.remove('light', 'dark', 'auto');
    clone.classList.add(isDark() ? 'dark' : 'light');
    return new XMLSerializer().serializeToString(clone);
  }

  // The part of the drawing on screen now, in the svg's own units.
  function visibleBox(svgEl) {
    var r = svgEl.getBoundingClientRect(), m = svgEl.getScreenCTM().inverse(), p = svgEl.createSVGPoint();
    p.x = r.left; p.y = r.top;
    var a = p.matrixTransform(m);
    p.x = r.right; p.y = r.bottom;
    var b = p.matrixTransform(m);
    return { box: [a.x, a.y, b.x - a.x, b.y - a.y], size: [Math.round(r.width), Math.round(r.height)] };
  }

  /* The whole page as a standalone file: its data block replaced by the current layout, the
   * helper's saved state (hidden categories, collapsed containers, zoom) in #ix-state. */
  function htmlText(spec, box, state) {
    var doc = cleanClone(document.documentElement);
    stripIx(doc);
    doc.removeAttribute('data-embedded');
    doc.querySelector('#spec').textContent = escapeJson(JSON.stringify(spec));
    var body = doc.querySelector('body');
    body.removeAttribute('data-ready');
    body.removeAttribute('data-physics');
    body.removeAttribute('data-sim');
    var flow = doc.querySelector('#flow');
    if (flow) flow.setAttribute('aria-pressed', 'false');
    var physics = doc.querySelector('#physics');
    if (physics) physics.setAttribute('aria-pressed', 'false');
    var status = doc.querySelector('#selection-status');
    if (status) status.textContent = '';
    var card = doc.querySelector('#details');
    if (card) card.setAttribute('hidden', '');
    var saved = doc.querySelector('#ix-state');
    if (!saved) {
      saved = document.createElement('script');
      saved.setAttribute('type', 'application/json');
      saved.id = 'ix-state';
      body.insertBefore(saved, body.firstChild);
    }
    saved.textContent = escapeJson(JSON.stringify(state));
    setCanvas(doc.querySelector('svg'), box, null);
    return '<!doctype html>\n' + doc.outerHTML + '\n';
  }

  /* options:
   *   svg, vp        d3 selections of the <svg> and its g.viewport
   *   extent         zoom scale extent, default [0.2, 6]
   *   maxFit         fitting never blows a small diagram up past this
   *   title, name    file names for exports ('diagram' or 'graph')
   *   snapshot()     the spec object with the current state, for the HTML export
   *   beforeExport() settle anything moving before a picture is taken
   *   onReset()      put the diagram back as it was drawn
   *   onEscape()     clear the page's own selection
   * Call start() once the page has bound its behaviour: it fits the view and creates the
   * helper (which restores a saved state, so it must come last).
   */
  function init(o) {
    var svg = o.svg, vp = o.vp, ix = null;
    var dots = svg.select('pattern#dots');
    var extent = o.extent || [0.2, 6];
    var moved = false;  // the reader zoomed or panned since the last Fit / Reset

    var zoom = d3.zoom()
      .scaleExtent(extent)
      .filter(function (event) {
        // a drag that starts on a node moves the node, it does not pan the page
        if (event.target.closest && event.target.closest('g.node') && event.type !== 'wheel') return false;
        return (!event.ctrlKey || event.type === 'wheel') && !event.button;
      })
      .on('zoom', function (event) {
        vp.attr('transform', event.transform);
        // the dotted canvas pans and zooms with the drawing
        if (!dots.empty()) dots.attr('patternTransform', event.transform.toString());
        if (event.sourceEvent) moved = true;
        if (ix) ix.showZoom(event.transform.k);
      });
    svg.call(zoom).on('dblclick.zoom', null);

    function go(t, duration) {
      if (reducedMotion() || !duration) svg.call(zoom.transform, t);
      else svg.transition().duration(duration).call(zoom.transform, t);
    }
    function fitTo(box, cap, instant) {
      var vb = svg.node().viewBox.baseVal;
      if (!box.width || !box.height) return;
      var k = Math.min(cap || 4, Math.max(extent[0], 0.94 * Math.min(vb.width / box.width, vb.height / box.height)));
      var t = d3.zoomIdentity
        .translate(vb.x + vb.width / 2 - k * (box.x + box.width / 2), vb.y + vb.height / 2 - k * (box.y + box.height / 2))
        .scale(k);
      moved = true;
      go(t, instant === true ? 0 : 250);
    }
    // Fit (and the first view) never blows a small diagram up past o.maxFit; focus may.
    function fit(instant) { fitTo(vp.node().getBBox(), o.maxFit, instant); moved = false; }

    function local(el, x, y) {
      var p = svg.node().createSVGPoint();
      p.x = x; p.y = y;
      return p.matrixTransform(el.getScreenCTM().inverse());
    }
    function screenCentre() {
      var r = svg.node().getBoundingClientRect();
      return [r.left + r.width / 2, r.top + r.height / 2];
    }
    // d3.zoom is the engine; the helper's buttons, keys and saved view drive it
    var engine = {
      zoomBy: function (f) {
        moved = true;
        if (reducedMotion()) svg.call(zoom.scaleBy, f);
        else svg.transition().duration(150).call(zoom.scaleBy, f);
      },
      fit: function () { fit(); },
      reset: function () { go(d3.zoomIdentity, 250); moved = false; },
      scale: function () { return d3.zoomTransform(svg.node()).k; },
      // the view as the drawing point in the middle and the on-screen scale, so it reopens
      // the same whatever the exported canvas grew to
      saveView: function () {
        if (!moved) return null;
        var c = screenCentre(), p = local(vp.node(), c[0], c[1]);
        return { cx: p.x, cy: p.y, z: vp.node().getScreenCTM().a };
      },
      loadView: function (v) {
        if (!v || !isFinite(v.z) || !isFinite(v.cx) || !isFinite(v.cy)) return;
        var c = screenCentre(), q = local(svg.node(), c[0], c[1]);
        var k = Math.max(extent[0], Math.min(extent[1], v.z / svg.node().getScreenCTM().a));
        go(d3.zoomIdentity.translate(q.x - k * v.cx, q.y - k * v.cy).scale(k), 0);
        moved = true;
      }
    };

    function button(id, fn) {
      var el = document.getElementById(id);
      if (el) el.addEventListener('click', fn);
    }
    button('theme', function () { setTheme(svg.node(), isDark() ? 'light' : 'dark'); });
    button('flow', function () {
      var on = !svg.classed('flow');
      svg.classed('flow', on);
      this.setAttribute('aria-pressed', String(on));
    });

    // ------------------------------------------------------------ detail card
    var card = document.getElementById('details');
    function hideDetails() { if (card) card.hidden = true; }
    /* info: {kind, title, sub, note, docs, color, links: [{heading, items: [{id, label, via}]}]}
     * onPick(id) is called when a linked node in the card is clicked. */
    function showDetails(info, onPick) {
      if (!card) return;
      document.getElementById('d-kind').textContent = info.kind || '';
      document.getElementById('d-title').textContent = info.title || '';
      document.getElementById('d-sub').textContent = info.sub || '';
      document.getElementById('d-note').textContent = info.note || '';
      document.getElementById('d-dot').style.background = info.color || '';
      var links = document.getElementById('d-links');
      links.textContent = '';
      (info.links || []).forEach(function (section) {
        if (!section.items.length) return;
        var h = document.createElement('div'); h.className = 'h'; h.textContent = section.heading;
        links.appendChild(h);
        section.items.forEach(function (item) {
          var b = document.createElement('button'); b.type = 'button';
          b.textContent = item.label;
          if (item.via) { var v = document.createElement('span'); v.className = 'via'; v.textContent = '  ' + item.via; b.appendChild(v); }
          b.addEventListener('click', function (event) { event.stopPropagation(); if (onPick) onPick(item.id); });
          links.appendChild(b);
        });
      });
      var docs = document.getElementById('d-docs');
      docs.hidden = !info.docs;
      docs.onclick = function (event) { event.stopPropagation(); openLink(info.docs); };
      card.hidden = false;
    }
    if (card) {
      document.getElementById('details-close').addEventListener('click', function (event) {
        event.stopPropagation(); hideDetails(); if (o.onCloseDetails) o.onCloseDetails();
      });
      card.addEventListener('click', function (event) { event.stopPropagation(); });
      card.addEventListener('pointerdown', function (event) { event.stopPropagation(); });
    }

    // while a node is dragged the tooltip would only get in the way
    function dragging(on) { if (ix) ix.pauseHover(on); }

    // fitFirst: open fitted to the frame, without an animation (the force graph's canvas
    // already is its drawing, so it opens as drawn)
    function start(fitFirst) {
      if (fitFirst !== false) fit(true);
      var legend = svg.selectAll('g.legend [data-legend]').nodes();
      var cats = legend.map(function (el) {
        var label = el.querySelector('.t-legend'), swatch = el.querySelector('.swatch');
        return { key: el.getAttribute('data-legend'), label: label ? label.textContent : el.getAttribute('data-legend'),
          color: swatch ? getComputedStyle(swatch).stroke : '' };
      });
      ix = UmlInteract.create({
        main: document.querySelector('main'), scope: svg.node(), toolbar: document.querySelector('header .bar'),
        name: o.title || o.name, engine: engine, cats: cats, catsTitle: 'Legend', groupsTitle: 'Containers',
        foldAt: o.foldAt,
        content: function () { return svg.node(); },
        svgText: function () { return svgText(svg.node(), canvasBox(svg, vp)); },
        viewSvgText: function () { var v = visibleBox(svg.node()); return svgText(svg.node(), v.box, true, v.size); },
        htmlText: function (state) { return htmlText(o.snapshot(), canvasBox(svg, vp), state); },
        beforeExport: function () { if (o.beforeExport) o.beforeExport(); },
        onReset: function () { if (o.onReset) o.onReset(); },
        onEscape: function () { hideDetails(); if (o.onEscape) o.onEscape(); }
      });
      legend.forEach(function (el) { ix.bindLegend(el, el.getAttribute('data-legend')); });
      ix.showZoom(d3.zoomTransform(svg.node()).k);
      return ix;
    }

    function placeFolds() { if (ix) ix.placeFolds(); }
    return { zoom: zoom, fit: fit, fitTo: fitTo, button: button, dragging: dragging, start: start, placeFolds: placeFolds,
      showDetails: showDetails, hideDetails: hideDetails, get ix() { return ix; } };
  }

  return { init: init };
})();
