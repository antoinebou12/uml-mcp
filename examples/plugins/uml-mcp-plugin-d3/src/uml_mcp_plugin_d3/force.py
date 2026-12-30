"""Force-directed graph: a deterministic layout, and the static SVG snapshot of it.

The browser runs the real ``d3-force`` simulation. It starts from the positions computed
here, so the page opens near its settled shape instead of jittering from a spiral, and the
``svg`` output is the same picture. Large graphs skip the simulation (it is quadratic) and
use a ring layout, grouped by ``group``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from html import escape

from mcp_core.plugins.interact import ix_attrs

from .layout import mono_width
from .spec import ForceSpec
from .svg import canvas_svg, root_open
from .theme import CATEGORIES

#: above this many nodes the quadratic simulation is replaced by a ring layout
SIMULATE_UP_TO = 150
MARGIN = 70
LEGEND_W = 200

# ------------------------------------------------------------------ link labels
#: A link label's box: the text width plus this on each side, and this tall.
LABEL_PAD = 3.0
LABEL_H = 14.0
#: Where along its link a label may sit (the middle first), and on which side of it:
#: 0 is on the line (the text halo breaks it), +-1 just clear of it, +-2 and +-3 further out.
LABEL_TS = (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8)
LABEL_SIDES = (0, 1, -1, 2, -2, 3, -3)
#: Above this much work (labels x obstacles) labels stay at their link's middle: the
#: search is quadratic and a huge graph is unreadable at that density anyway.
LABEL_BUDGET = 100_000

Rect = tuple[float, float, float, float]


def caption_rect(x: float, y: float, r: float, width: float) -> Rect:
    """The box of a node's caption, drawn centred under its circle."""
    return (x - width / 2 - 2, y + r + 3, width + 4, 15.0)


def _rects_meet(a: Rect, b: Rect) -> bool:
    return (
        a[0] < b[0] + b[2]
        and b[0] < a[0] + a[2]
        and a[1] < b[1] + b[3]
        and b[1] < a[1] + a[3]
    )


def _circle_meets(cx: float, cy: float, r: float, rect: Rect) -> bool:
    qx = min(max(cx, rect[0]), rect[0] + rect[2])
    qy = min(max(cy, rect[1]), rect[1] + rect[3])
    return (qx - cx) * (qx - cx) + (qy - cy) * (qy - cy) < r * r


def segment_meets(seg: Rect, rect: Rect) -> bool:
    """Whether the segment ``(x1, y1, x2, y2)`` crosses the box (Liang-Barsky clipping)."""
    x1, y1, x2, y2 = seg
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x1 - rect[0]),
        (dx, rect[0] + rect[2] - x1),
        (-dy, y1 - rect[1]),
        (dy, rect[1] + rect[3] - y1),
    ):
        if p == 0:
            if q < 0:
                return False
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return False
            t0 = max(t0, r)
        else:
            if r < t0:
                return False
            t1 = min(t1, r)
    return t0 < t1


def place_link_labels(
    nodes: list[dict], links: list[dict]
) -> list[tuple[float, float, int, int] | None]:
    """Where each link's label goes: ``(x, y, t index, side index)``, or None without one.

    ``nodes`` carry ``x``, ``y``, ``r`` and ``cw`` (caption width); ``links`` carry ``a`` and
    ``b`` (node indexes) and ``w`` (label width, 0 for none). A label tries the spots along
    its link (``LABEL_TS``) on the line, then beside it (``LABEL_SIDES``), and takes the
    first whose box meets no circle, caption, other link or other label; when none is
    clear, the one meeting the fewest. Labels are placed in order, then a label that still
    meets something is placed again against all the others (twice), so an early label
    makes room for a later one. ``place`` in labels.js is the browser's twin.
    """
    circles = [(n["x"], n["y"], n["r"] + 2) for n in nodes]
    captions = [caption_rect(n["x"], n["y"], n["r"], n["cw"]) for n in nodes]
    segs = [
        (nodes[k["a"]]["x"], nodes[k["a"]]["y"], nodes[k["b"]]["x"], nodes[k["b"]]["y"])
        for k in links
    ]
    labelled = sum(1 for k in links if k["w"])
    search = labelled * (len(nodes) + len(links)) <= LABEL_BUDGET
    rects: list[Rect | None] = [None] * len(links)
    out: list[tuple[float, float, int, int] | None] = [None] * len(links)

    def score(i: int, rect: Rect, limit: int) -> int:
        """How many things the label's box meets, counting no further than ``limit``."""
        x1, y1 = rect[0], rect[1]
        x2, y2 = x1 + rect[2], y1 + rect[3]
        found = 0
        for j, (sx1, sy1, sx2, sy2) in enumerate(segs):
            # most links are nowhere near: skip them before the exact test
            if (
                (sx1 < x1 and sx2 < x1)
                or (sx1 > x2 and sx2 > x2)
                or (sy1 < y1 and sy2 < y1)
                or (sy1 > y2 and sy2 > y2)
                or j == i
            ):
                continue
            if segment_meets(segs[j], rect):
                found += 1
                if found >= limit:
                    return found
        for cx, cy, r in circles:
            if _circle_meets(cx, cy, r, rect):
                found += 1
        for caption in captions:
            if _rects_meet(caption, rect):
                found += 1
        if found >= limit:
            return found
        for j, other in enumerate(rects):
            if other is not None and j != i and _rects_meet(other, rect):
                found += 1
        return found

    def place(i: int) -> None:
        ax, ay, bx, by = segs[i]
        dx, dy = bx - ax, by - ay
        length = math.sqrt(dx * dx + dy * dy) or 1.0
        nx, ny = -dy / length, dx / length
        bw, bh = links[i]["w"] + 2 * LABEL_PAD, LABEL_H
        step = abs(nx) * bw / 2 + abs(ny) * bh / 2 + 2
        best: tuple[float, float, int, int] = (ax + dx * 0.5, ay + dy * 0.5, 0, 0)
        best_rect: Rect = (best[0] - bw / 2, best[1] - bh / 2, bw, bh)
        best_score = 1 << 30
        for si, side in enumerate(LABEL_SIDES if search else (0,)):
            for ti, t in enumerate(LABEL_TS if search else (0.5,)):
                cx = ax + dx * t + nx * step * side
                cy = ay + dy * t + ny * step * side
                rect = (cx - bw / 2, cy - bh / 2, bw, bh)
                found = score(i, rect, best_score) if search else 0
                if found < best_score:
                    best, best_rect, best_score = (cx, cy, ti, si), rect, found
                if found == 0:
                    break
            if best_score == 0:
                break
        out[i], rects[i] = best, best_rect

    for i, link in enumerate(links):
        if link["w"]:
            place(i)
    if search:
        for _ in range(2):
            for i, rect in enumerate(rects):
                if rect is not None and score(i, rect, 1) > 0:
                    place(i)
    return out


def label_inputs(
    model_nodes: list[dict], model_links: list[dict]
) -> tuple[list[dict], list[dict]]:
    """The inputs of :func:`place_link_labels` for a model's nodes and links."""
    index = {n["id"]: i for i, n in enumerate(model_nodes)}
    nodes = [
        {"x": n["x"], "y": n["y"], "r": n["r"], "cw": mono_width(n["label"], 11)}
        for n in model_nodes
    ]
    links = [
        {
            "a": index[k["source"]],
            "b": index[k["target"]],
            "w": mono_width(k["label"], 10) if k["label"] else 0,
        }
        for k in model_links
    ]
    return nodes, links


@dataclass
class ForceModel:
    nodes: list[dict]
    links: list[dict]
    legend: list[dict]
    width: float
    height: float


def _radius(size: float) -> float:
    # large enough to hold a service icon
    return 12 + 6 * size


def _service(node) -> dict:
    """The icon and docs of a node: from its ``service``, or from its label when that
    names known software ("Postgres", "Redis"). Unknown names get no icon."""
    from .docs import docs_url
    from .icons import resolve_service

    probe = node.service or node.label or node.id
    r = resolve_service(probe, None, "generic")
    known = bool(node.service) or r.kind != "service" or r.provider == "tech"
    if not known:
        return {"kind": "", "provider": "", "sub": "", "docs": node.docs or ""}
    return {
        "kind": r.kind,
        "provider": r.provider,
        "sub": r.name if node.service else "",
        "brand": r.name,
        "docs": node.docs or docs_url(probe, r.provider, r.name) or "",
    }


def _simulate(
    n: int, links: list[tuple[int, int]], radii: list[float], spec: ForceSpec
) -> list[list[float]]:
    # d3's phyllotaxis start, then the same link / many-body / centre / collide forces
    pos = [
        [
            10 * math.sqrt(0.5 + i) * math.cos(i * math.pi * (3 - math.sqrt(5))),
            10 * math.sqrt(0.5 + i) * math.sin(i * math.pi * (3 - math.sqrt(5))),
        ]
        for i in range(n)
    ]
    vel = [[0.0, 0.0] for _ in range(n)]
    degree = [0] * n
    for a, b in links:
        degree[a] += 1
        degree[b] += 1
    ticks = min(300, max(60, 1_200_000 // max(1, n * (n - 1) // 2)))
    alpha, alpha_min = 1.0, 0.001
    decay = 1 - alpha_min ** (1 / ticks)
    for _ in range(ticks):
        alpha += (0 - alpha) * decay
        for a, b in links:
            dx = pos[b][0] + vel[b][0] - pos[a][0] - vel[a][0] or 1e-6
            dy = pos[b][1] + vel[b][1] - pos[a][1] - vel[a][1] or 1e-6
            dist = math.hypot(dx, dy)
            pull = (dist - spec.distance) / dist * alpha / min(degree[a], degree[b])
            dx, dy = dx * pull, dy * pull
            bias = degree[a] / (degree[a] + degree[b])
            vel[b][0] -= dx * bias
            vel[b][1] -= dy * bias
            vel[a][0] += dx * (1 - bias)
            vel[a][1] += dy * (1 - bias)
        strength = spec.charge * alpha
        for i in range(n):
            (xi, yi), ri, (vxi, vyi) = pos[i], radii[i], vel[i]
            for j in range(i + 1, n):
                pj, vj = pos[j], vel[j]
                dx, dy = pj[0] - xi, pj[1] - yi
                d2 = dx * dx + dy * dy
                if d2 < 1:
                    d2 = math.sqrt(d2) if d2 else 1.0
                w = strength / d2
                fx, fy = dx * w, dy * w
                vxi += fx
                vyi += fy
                vj[0] -= fx
                vj[1] -= fy
                gap = ri + radii[j] + 6
                if d2 < gap * gap:  # keep circles apart (the collision force)
                    d = math.sqrt(d2) or 1e-6
                    push = (gap - d) / d * 0.5
                    vxi -= dx * push
                    vyi -= dy * push
                    vj[0] += dx * push
                    vj[1] += dy * push
            vel[i][0], vel[i][1] = vxi, vyi
        mx = sum(p[0] for p in pos) / n
        my = sum(p[1] for p in pos) / n
        for i in range(n):
            vel[i][0] *= 0.6
            vel[i][1] *= 0.6
            pos[i][0] += vel[i][0] - mx
            pos[i][1] += vel[i][1] - my
    return pos


def _ring(n: int, order: list[int]) -> list[list[float]]:
    radius = max(160.0, n * 11 / (2 * math.pi))
    pos = [[0.0, 0.0] for _ in range(n)]
    for rank, i in enumerate(order):
        angle = 2 * math.pi * rank / n
        pos[i] = [radius * math.cos(angle), radius * math.sin(angle)]
    return pos


def build(spec: ForceSpec) -> ForceModel:
    index = {node.id: i for i, node in enumerate(spec.nodes)}
    n = len(spec.nodes)
    pairs = [(index[link.source], index[link.target]) for link in spec.links]
    radii = [_radius(node.size) for node in spec.nodes]

    groups: list[str] = []
    for node in spec.nodes:
        if node.group and node.group not in groups:
            groups.append(node.group)
    category = {g: CATEGORIES[i % len(CATEGORIES)] for i, g in enumerate(groups)}
    counts = {g: 0 for g in groups}
    for node in spec.nodes:
        if node.group:
            counts[node.group] += 1

    if n == 1:
        pos = [[0.0, 0.0]]
    elif n <= SIMULATE_UP_TO:
        pos = _simulate(n, pairs, radii, spec)
    else:
        order = sorted(
            range(n), key=lambda i: (spec.nodes[i].group or "", spec.nodes[i].id)
        )
        pos = _ring(n, order)

    label_w = [mono_width(node.label or node.id, 11) for node in spec.nodes]
    x1 = min(p[0] - max(r, w / 2) for p, r, w in zip(pos, radii, label_w, strict=True))
    y1 = min(p[1] - r for p, r in zip(pos, radii, strict=True))
    x2 = max(p[0] + max(r, w / 2) for p, r, w in zip(pos, radii, label_w, strict=True))
    y2 = max(p[1] + r + 18 for p, r in zip(pos, radii, strict=True))
    top = MARGIN + (30 if spec.title else 0)
    dx, dy = MARGIN - x1, top - y1
    nodes = [
        {
            "id": node.id,
            "label": node.label or node.id,
            "group": node.group or "",
            "category": category.get(node.group or "", "external"),
            "r": round(radii[i], 1),
            "note": node.note or "",
            **_service(node),
            "x": round(pos[i][0] + dx, 1),
            "y": round(pos[i][1] + dy, 1),
        }
        for i, node in enumerate(spec.nodes)
    ]
    links = [
        {
            "source": link.source,
            "target": link.target,
            "label": link.label or "",
            "value": link.value,
        }
        for link in spec.links
    ]
    legend = [{"name": g, "category": category[g], "count": counts[g]} for g in groups]
    legend_w = LEGEND_W if legend else 0  # its own column, so it never covers a node
    return ForceModel(
        nodes, links, legend, x2 - x1 + 2 * MARGIN + legend_w, y2 - y1 + MARGIN + top
    )


def _node_icon(node: dict) -> str:
    """A brand logo or service glyph centred in the circle (moved by the page's ticks)."""
    from .brand_icons import brand_svg
    from .icons import KINDS
    from .svg import _place_svg

    if not node.get("kind"):
        return ""
    s = round(node["r"] * 1.15, 1)
    brand = (
        brand_svg(node["provider"], node.get("brand", ""))
        if node["provider"] == "tech"
        else ""
    )
    inner = (
        _place_svg(brand, -s / 2, -s / 2, s)
        if brand
        else f'<g class="glyph" transform="translate({-s / 2} {-s / 2}) scale({s / 24:.3f})">'
        f"{KINDS.get(node['kind'], KINDS['service'])}</g>"
    )
    return (
        f'<g class="f-icon" transform="translate({_fmt(node["x"])} {_fmt(node["y"])})">'
        f"{inner}</g>"
    )


def _fmt(value: float) -> str:
    text = f"{value:.1f}"
    return text.removesuffix(".0")


def force_svg(model: ForceModel, spec: ForceSpec, *, page: bool = False) -> str:
    """The graph as an ``<svg>`` element (the ``svg`` output and the page's no-script view)."""
    by_id = {node["id"]: node for node in model.nodes}
    parts = [
        root_open(
            dom_id="graph",
            classes=f"d3d force {spec.theme}",
            label=spec.title or "Force-directed graph",
            width=model.width,
            height=model.height,
            page=page,
        ),
        canvas_svg(model.width, model.height, page=page),
        '<g class="viewport">',
    ]
    if spec.title and not page:  # the page already shows the title in its header
        parts.append(
            f'<text class="t-heading" x="40" y="38">{escape(spec.title)}</text>'
        )
    parts.append('<g class="links">')
    for link in model.links:
        a, b = by_id[link["source"]], by_id[link["target"]]
        dxl, dyl = b["x"] - a["x"], b["y"] - a["y"]
        dist = math.hypot(dxl, dyl) or 1.0
        # stop at the circle's edge so an arrowhead is not hidden under the node
        tx = b["x"] - dxl / dist * (b["r"] + (3 if spec.directed else 0))
        ty = b["y"] - dyl / dist * (b["r"] + (3 if spec.directed else 0))
        marker = ' marker-end="url(#arrow)"' if spec.directed else ""
        ix = (
            ix_attrs(from_=link["source"], to=link["target"], label=link["label"])
            if page
            else ""
        )
        parts.append(
            f'<line class="f-link"{ix} data-source="{escape(link["source"], quote=True)}" '
            f'data-target="{escape(link["target"], quote=True)}" x1="{_fmt(a["x"])}" '
            f'y1="{_fmt(a["y"])}" x2="{_fmt(tx)}" y2="{_fmt(ty)}" '
            f'stroke-width="{_fmt(1 + min(float(link["value"]), 6) * 0.5)}"{marker}/>'
        )
    parts.append("</g>")
    parts.append('<g class="link-labels">')
    spots = place_link_labels(*label_inputs(model.nodes, model.links))
    for link, spot in zip(model.links, spots, strict=True):
        if not link["label"] or spot is None:
            continue
        ix = ix_attrs(from_=link["source"], to=link["target"]) if page else ""
        # the text's middle sits on the spot (10px type: the baseline 3.5 below it)
        parts.append(
            f'<text class="t-llabel"{ix} x="{_fmt(spot[0])}" '
            f'y="{_fmt(spot[1] + 3.5)}">{escape(link["label"])}</text>'
        )
    parts.append("</g>")
    parts.append('<g class="nodes">')
    for node in model.nodes:
        info = "\n".join(
            line for line in (node["group"], node.get("sub", ""), node["note"]) if line
        )
        ix = (
            ix_attrs(node=node["id"], cat=node["group"], label=node["label"], info=info)
            if page
            else ""
        )
        parts.append(
            f'<g class="node cat-{node["category"]}" data-id="{escape(node["id"], quote=True)}"{ix}>'
            f'<circle class="f-mask" cx="{_fmt(node["x"])}" cy="{_fmt(node["y"])}" '
            f'r="{_fmt(node["r"])}"/>'
            f'<circle class="f-node" cx="{_fmt(node["x"])}" cy="{_fmt(node["y"])}" '
            f'r="{_fmt(node["r"])}"/>'
            f"{_node_icon(node)}"
            f'<text class="t-flabel" x="{_fmt(node["x"])}" y="{_fmt(node["y"] + node["r"] + 14)}">'
            f"{escape(node['label'])}</text></g>"
        )
    parts.append("</g>")
    if model.legend:
        left = model.width - LEGEND_W + 16
        parts.append(
            f'<g class="legend" transform="translate({_fmt(left)} 56)">'
            '<text class="t-legend-head" x="0" y="0">Legend</text>'
        )
        for i, item in enumerate(model.legend):
            y = 24 + i * 22
            name = item["name"]
            parts.append(
                f'<g class="cat-{item["category"]}" data-legend="{escape(name, quote=True)}">'
                f'<circle class="swatch" cx="6" cy="{y - 4}" r="6"/>'
                f'<text class="t-legend" x="20" y="{y}">{escape(name)}</text>'
                f'<text class="t-count" x="{_fmt(20 + mono_width(name, 11) + 6)}" y="{y}">'
                f"{item['count']}</text></g>"
            )
        parts.append("</g>")
    parts.append("</g></svg>")
    from .svg import share_logos

    return share_logos("".join(parts))
