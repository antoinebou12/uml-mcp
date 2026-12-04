/* Where the labels of a force graph's links go, clear of circles, captions, other links
 * and other labels. The browser twin of place_link_labels in force.py: keep them equal
 * (a test runs both on the same graphs).
 */
var UmlLabels = (function () {
  'use strict';

  var PAD = 3, H = 14;
  var TS = [0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8];
  var SIDES = [0, 1, -1, 2, -2, 3, -3];
  var BUDGET = 100000;

  function captionRect(x, y, r, width) { return [x - width / 2 - 2, y + r + 3, width + 4, 15]; }

  function rectsMeet(a, b) {
    return a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3];
  }

  function circleMeets(cx, cy, r, rect) {
    var qx = Math.min(Math.max(cx, rect[0]), rect[0] + rect[2]);
    var qy = Math.min(Math.max(cy, rect[1]), rect[1] + rect[3]);
    return (qx - cx) * (qx - cx) + (qy - cy) * (qy - cy) < r * r;
  }

  // Liang-Barsky: does the segment [x1, y1, x2, y2] cross the box?
  function segmentMeets(seg, rect) {
    var dx = seg[2] - seg[0], dy = seg[3] - seg[1], t0 = 0, t1 = 1;
    var checks = [[-dx, seg[0] - rect[0]], [dx, rect[0] + rect[2] - seg[0]],
      [-dy, seg[1] - rect[1]], [dy, rect[1] + rect[3] - seg[1]]];
    for (var i = 0; i < 4; i++) {
      var p = checks[i][0], q = checks[i][1];
      if (p === 0) { if (q < 0) return false; continue; }
      var r = q / p;
      if (p < 0) { if (r > t1) return false; t0 = Math.max(t0, r); }
      else { if (r < t0) return false; t1 = Math.min(t1, r); }
    }
    return t0 < t1;
  }

  /* nodes: [{x, y, r, cw}], links: [{a, b, w}] (node indexes, label width or 0).
   * Returns [x, y, t index, side index] per link, or null for a link without a label.
   * Labels are placed in order, then one that still meets something is placed again
   * against all the others (twice), so an early label makes room for a later one. */
  function place(nodes, links) {
    var circles = nodes.map(function (n) { return [n.x, n.y, n.r + 2]; });
    var captions = nodes.map(function (n) { return captionRect(n.x, n.y, n.r, n.cw); });
    var segs = links.map(function (k) { return [nodes[k.a].x, nodes[k.a].y, nodes[k.b].x, nodes[k.b].y]; });
    var labelled = links.filter(function (k) { return k.w; }).length;
    var search = labelled * (nodes.length + links.length) <= BUDGET;
    var rects = links.map(function () { return null; }), out = links.map(function () { return null; });

    function score(i, rect) {
      var found = 0, j;
      for (j = 0; j < circles.length; j++) if (circleMeets(circles[j][0], circles[j][1], circles[j][2], rect)) found++;
      for (j = 0; j < captions.length; j++) if (rectsMeet(captions[j], rect)) found++;
      for (j = 0; j < segs.length; j++) if (j !== i && segmentMeets(segs[j], rect)) found++;
      for (j = 0; j < rects.length; j++) if (j !== i && rects[j] !== null && rectsMeet(rects[j], rect)) found++;
      return found;
    }

    function placeOne(i) {
      var ax = segs[i][0], ay = segs[i][1], dx = segs[i][2] - ax, dy = segs[i][3] - ay;
      var length = Math.sqrt(dx * dx + dy * dy) || 1;
      var nx = -dy / length, ny = dx / length;
      var bw = links[i].w + 2 * PAD, bh = H;
      var step = Math.abs(nx) * bw / 2 + Math.abs(ny) * bh / 2 + 2;
      var best = [ax + dx * 0.5, ay + dy * 0.5, 0, 0];
      var bestRect = [best[0] - bw / 2, best[1] - bh / 2, bw, bh], bestScore = -1;
      var sides = search ? SIDES : [0], ts = search ? TS : [0.5];
      for (var si = 0; si < sides.length; si++) {
        for (var ti = 0; ti < ts.length; ti++) {
          var cx = ax + dx * ts[ti] + nx * step * sides[si];
          var cy = ay + dy * ts[ti] + ny * step * sides[si];
          var rect = [cx - bw / 2, cy - bh / 2, bw, bh];
          var found = search ? score(i, rect) : 0;
          if (bestScore < 0 || found < bestScore) { best = [cx, cy, ti, si]; bestRect = rect; bestScore = found; }
          if (found === 0) break;
        }
        if (bestScore === 0) break;
      }
      out[i] = best;
      rects[i] = bestRect;
    }

    links.forEach(function (link, i) { if (link.w) placeOne(i); });
    if (search) {
      for (var pass = 0; pass < 2; pass++) {
        for (var i = 0; i < rects.length; i++) if (rects[i] !== null && score(i, rects[i]) > 0) placeOne(i);
      }
    }
    return out;
  }

  // The spot of a label already placed, after its link moved (between full placements).
  function follow(nodes, link, spot) {
    var a = nodes[link.a], b = nodes[link.b];
    var dx = b.x - a.x, dy = b.y - a.y, length = Math.sqrt(dx * dx + dy * dy) || 1;
    var nx = -dy / length, ny = dx / length, t = TS[spot[2]], side = SIDES[spot[3]];
    var step = Math.abs(nx) * (link.w + 2 * PAD) / 2 + Math.abs(ny) * H / 2 + 2;
    return [a.x + dx * t + nx * step * side, a.y + dy * t + ny * step * side, spot[2], spot[3]];
  }

  return { place: place, follow: follow, captionRect: captionRect, segmentMeets: segmentMeets };
})();
if (typeof module !== 'undefined' && module.exports) module.exports = UmlLabels;
