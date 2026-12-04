"""From a graph to a layered tree: who is shown, at which level, and where.

The root sits at the left, its direct dependencies in the next column and transitive
ones further right. A package reached along several paths appears once, under the
parent that reaches it first (breadth first, so at its shallowest level); the other
parents are listed as ``also required by``.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field

from .model import KIND_RANK, Edge, Graph, Package

#: Hard ceiling for ``plugins.settings.deps.max_nodes``.
MAX_NODES = 2000
#: Default number of packages drawn; the rest are summarised in a notice.
DEFAULT_MAX_NODES = 300

ROW = 30
PILL_H = 22
COL_GAP = 46
CHAR_W = 6.6


@dataclass
class Tree:
    graph: Graph
    order: list[str]  # shown packages, breadth first from the root
    parent: dict[str, str | None]
    children: dict[str, list[str]]
    depth: dict[str, int]
    edges: list[Edge]  # every edge between shown packages
    total: int  # packages reachable from the root
    unreachable: int  # packages nothing in the tree depends on
    duplicates: dict[str, list[str]]  # name -> ids, for names with several versions
    pos: dict[str, tuple[float, float]] = field(default_factory=dict)
    widths: dict[str, float] = field(default_factory=dict)
    columns: list[float] = field(default_factory=list)

    @property
    def capped(self) -> bool:
        return len(self.order) < self.total


def label(package: Package, requested: str = "") -> str:
    """Pill text: ``name@version``, or ``name range`` when only a range is known."""
    if package.version:
        return f"{package.name}@{package.version}"
    return f"{package.name} {requested}".strip() if requested else package.name


#: Room inside a pill for the ``×N`` mark of a package installed in several versions.
DUP_W = 22


def pill_width(text: str, licence: str, dup: bool = False) -> float:
    width = 22 + len(text) * CHAR_W
    if licence:
        width += 12 + min(len(licence), 12) * 5.6
    return round(min(width, 340) + (DUP_W if dup else 0), 1)


def build(graph: Graph, max_nodes: int = DEFAULT_MAX_NODES) -> Tree:
    out: dict[str, list[Edge]] = {}
    for edge in graph.edges:
        out.setdefault(edge.source, []).append(edge)
    for edges in out.values():
        edges.sort(
            key=lambda e: (
                KIND_RANK.get(e.kind, 9),
                graph.packages[e.target].name.lower(),
                graph.packages[e.target].version,
            )
        )
    parent: dict[str, str | None] = {graph.root: None}
    depth = {graph.root: 0}
    order = [graph.root]
    queue = deque([graph.root])
    while queue:
        current = queue.popleft()
        for edge in out.get(current, []):
            if edge.target in parent:
                continue
            parent[edge.target] = current
            depth[edge.target] = depth[current] + 1
            order.append(edge.target)
            queue.append(edge.target)
    total = len(order)
    shown = order[: max(1, max_nodes)]
    keep = set(shown)
    children: dict[str, list[str]] = {pid: [] for pid in shown}
    for pid in shown[1:]:
        owner = parent[pid]
        assert owner is not None
        children[owner].append(pid)
    names: dict[str, list[str]] = {}
    for pid in shown:
        if not graph.packages[pid].root:
            names.setdefault(graph.packages[pid].name.lower(), []).append(pid)
    tree = Tree(
        graph=graph,
        order=shown,
        parent={pid: parent[pid] for pid in shown},
        children=children,
        depth={pid: depth[pid] for pid in shown},
        edges=[e for e in graph.edges if e.source in keep and e.target in keep],
        total=total,
        unreachable=len(graph.packages) - total,
        duplicates={n: ids for n, ids in names.items() if len(ids) > 1},
    )
    _place(tree)
    return tree


def requested(tree: Tree, pid: str) -> str:
    """The range the tree parent asked for (empty when unknown)."""
    owner = tree.parent.get(pid)
    for edge in tree.edges:
        if edge.source == owner and edge.target == pid:
            return edge.range
    return ""


def _place(tree: Tree) -> None:
    """Columns by depth (as wide as their widest pill); rows from a tidy tree walk."""
    packages = tree.graph.packages
    ranges = {(e.source, e.target): e.range for e in tree.edges}
    widest: dict[int, float] = {}
    dups = {pid for ids in tree.duplicates.values() for pid in ids}
    for pid in tree.order:
        owner = tree.parent[pid]
        text = label(packages[pid], ranges.get((owner, pid), "") if owner else "")
        width = pill_width(text, packages[pid].license, pid in dups)
        tree.widths[pid] = width
        level = tree.depth[pid]
        widest[level] = max(widest.get(level, 0.0), width)
    x = 0.0
    for level in range(max(widest) + 1):
        tree.columns.append(x)
        x += widest[level] + COL_GAP
    # an iterative post-order walk: leaves take the next row, parents centre on theirs
    row = 0
    ys: dict[str, float] = {}
    stack: list[tuple[str, bool]] = [(tree.graph.root, False)]
    while stack:
        pid, visited = stack.pop()
        kids = tree.children[pid]
        if kids and not visited:
            stack.append((pid, True))
            stack.extend((kid, False) for kid in reversed(kids))
            continue
        if kids:
            ys[pid] = (ys[kids[0]] + ys[kids[-1]]) / 2
        else:
            ys[pid] = row * ROW
            row += 1
        tree.pos[pid] = (tree.columns[tree.depth[pid]], ys[pid])


# ---------------------------------------------------------------------------- graph view
#
# The page's Graph view draws every edge as a straight line between dots on rings: the
# project in the middle, each level on its own ring, every package inside the angle of
# its tree parent. Names sit beside their dot, at the first spot that touches no other
# name, dot or line; a name with no free spot is left out of the drawing and shown on
# hover instead. Computed here (not in the page) so it is deterministic and tested.

RING = 150.0  # distance between levels
LEAF_GAP = 40.0  # arc length between neighbouring leaves
LABEL_H = 15.0  # the 10.5px font's ascent and descent, with a little room
LABEL_CHAR = 6.3  # 10.5px label font, a little wide on purpose
LABEL_MAX = 28
_CELL = 64.0

Box = tuple[float, float, float, float]  # x0, y0, x1, y1


@dataclass
class GraphView:
    """Dot centres, dot radii, the project pill and the placed names of the Graph view."""

    pos: dict[str, tuple[float, float]]
    radius: dict[str, float]
    root_box: Box
    #: name -> (text x, baseline y, anchor "start" | "middle" | "end", box)
    labels: dict[str, tuple[float, float, str, Box]]
    segments: list[tuple[str, str, tuple[float, float, float, float]]]

    def node_box(self, pid: str) -> Box:
        x, y = self.pos[pid]
        r = self.radius[pid]
        return (x - r, y - r, x + r, y + r)


def short_name(name: str, limit: int = LABEL_MAX) -> str:
    return name if len(name) <= limit else name[: limit - 1] + "…"


def label_width(text: str) -> float:
    return len(text) * LABEL_CHAR + 4  # + the 1.5px halo on each side


def dot_radius(incoming: int) -> float:
    return round(5 + min(7.0, incoming**0.5 * 2), 1)


def _overlap(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def segment_hits_box(seg: tuple[float, float, float, float], box: Box) -> bool:
    """Liang-Barsky: does the segment pass through the (open) box?"""
    x0, y0, x1, y1 = seg
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in (
        (-dx, x0 - box[0]),
        (dx, box[2] - x0),
        (-dy, y0 - box[1]),
        (dy, box[3] - y0),
    ):
        if p == 0:
            if q <= 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 >= t1:
            return False
    return True


class _Grid:
    """A coarse spatial hash, so placing names stays fast on large graphs."""

    def __init__(self) -> None:
        self.cells: dict[tuple[int, int], list[int]] = {}

    @staticmethod
    def _span(box: Box) -> list[tuple[int, int]]:
        c0, r0 = int(box[0] // _CELL), int(box[1] // _CELL)
        c1, r1 = int(box[2] // _CELL), int(box[3] // _CELL)
        return [(c, r) for c in range(c0, c1 + 1) for r in range(r0, r1 + 1)]

    def add_box(self, key: int, box: Box) -> None:
        for cell in self._span(box):
            self.cells.setdefault(cell, []).append(key)

    def add_segment(self, key: int, seg: tuple[float, float, float, float]) -> None:
        x0, y0, x1, y1 = seg
        steps = max(1, int(max(abs(x1 - x0), abs(y1 - y0)) / (_CELL / 2)))
        seen: set[tuple[int, int]] = set()
        for s in range(steps + 1):
            x = x0 + (x1 - x0) * s / steps
            y = y0 + (y1 - y0) * s / steps
            c, r = int(x // _CELL), int(y // _CELL)
            for dc in (-1, 0, 1):
                for dr in (-1, 0, 1):
                    seen.add((c + dc, r + dr))
        for cell in seen:
            self.cells.setdefault(cell, []).append(key)

    def near(self, box: Box) -> set[int]:
        found: set[int] = set()
        for cell in self._span(box):
            found.update(self.cells.get(cell, ()))
        return found


def _rings(tree: Tree) -> tuple[dict[str, float], float]:
    """Angles from a tidy walk (each leaf gets the same slice) and the first ring's radius."""
    angle: dict[str, float] = {}
    leaves = [pid for pid in tree.order[1:] if not tree.children[pid]]
    count = max(1, len(leaves))
    step = 2 * math.pi / count
    nxt = 0
    stack: list[tuple[str, bool]] = [(tree.graph.root, False)]
    while stack:
        pid, visited = stack.pop()
        kids = tree.children[pid]
        if kids and not visited:
            stack.append((pid, True))
            stack.extend((kid, False) for kid in reversed(kids))
            continue
        if pid == tree.graph.root:
            continue
        if kids:
            angle[pid] = (angle[kids[0]] + angle[kids[-1]]) / 2
        else:
            angle[pid] = nxt * step - math.pi / 2
            nxt += 1
    return angle, max(RING, LEAF_GAP * count / (2 * math.pi))


def _label_box(ax: float, ay: float, anchor: str, w: float) -> Box:
    """The room a name takes: ``ay`` is its middle, glyphs spill a pixel past the anchor."""
    x0 = ax - 1 if anchor == "start" else ax - w + 1 if anchor == "end" else ax - w / 2
    return (x0, ay - LABEL_H / 2, x0 + w, ay + LABEL_H / 2)


def _label_spots(
    at: tuple[float, float], r: float, w: float, outward: tuple[float, float]
) -> list[tuple[float, float, str, Box]]:
    """Spots around a dot, best first: away from the centre (the parent's line comes
    from inside), then close before far."""
    x, y = at
    h = LABEL_H
    spots = []
    for ring, gap in enumerate((3.0, 9.0, 18.0, 30.0)):
        d = r + gap
        for ax, ay, anchor in (
            (x + d, y, "start"),
            (x - d, y, "end"),
            (x, y - d - h / 2, "middle"),
            (x, y + d + h / 2, "middle"),
            (x + d * 0.7, y - d * 0.7 - h / 2, "start"),
            (x - d * 0.7, y - d * 0.7 - h / 2, "end"),
            (x + d * 0.7, y + d * 0.7 + h / 2, "start"),
            (x - d * 0.7, y + d * 0.7 + h / 2, "end"),
        ):
            box = _label_box(ax, ay, anchor, w)
            cx, cy = (box[0] + box[2]) / 2 - x, (box[1] + box[3]) / 2 - y
            facing = (cx * outward[0] + cy * outward[1]) / (math.hypot(cx, cy) or 1)
            spots.append((ring / 8 - facing, len(spots), (ax, ay, anchor, box)))
    return [spot for _, _, spot in sorted(spots)]


def graph_view(tree: Tree) -> GraphView:
    graph, root = tree.graph, tree.graph.root
    angle, first = _rings(tree)
    incoming: dict[str, int] = {}
    for edge in tree.edges:
        incoming[edge.target] = incoming.get(edge.target, 0) + 1
    rw = tree.widths[root]
    first = max(first, rw / 2 + 40)
    pos: dict[str, tuple[float, float]] = {root: (0.0, 0.0)}
    radius: dict[str, float] = {root: PILL_H / 2}
    for pid in tree.order[1:]:
        r = first + (tree.depth[pid] - 1) * RING
        pos[pid] = (
            round(r * math.cos(angle[pid]), 1),
            round(r * math.sin(angle[pid]), 1),
        )
        radius[pid] = dot_radius(incoming.get(pid, 0))
    root_box: Box = (-rw / 2, -PILL_H / 2, rw / 2, PILL_H / 2)
    segments = []
    for edge in tree.edges:
        (x0, y0), (x1, y1) = pos[edge.source], pos[edge.target]
        segments.append((edge.source, edge.target, (x0, y0, x1, y1)))
    view = GraphView(pos, radius, root_box, {}, segments)

    # everything a name must keep clear of
    blockers: list[Box] = []
    grid, lines = _Grid(), _Grid()
    for pid in tree.order:
        box = root_box if pid == root else view.node_box(pid)
        grid.add_box(len(blockers), box)
        blockers.append(box)
    for k, (_, _, seg) in enumerate(segments):
        lines.add_segment(k, seg)

    for pid in tree.order[1:]:
        width = label_width(short_name(graph.packages[pid].name))
        outward = (math.cos(angle[pid]), math.sin(angle[pid]))
        for ax, ay, anchor, box in _label_spots(pos[pid], radius[pid], width, outward):
            if any(_overlap(box, blockers[k]) for k in grid.near(box)):
                continue
            if any(segment_hits_box(segments[k][2], box) for k in lines.near(box)):
                continue
            view.labels[pid] = (round(ax, 1), round(ay + 4, 1), anchor, box)
            grid.add_box(len(blockers), box)
            blockers.append(box)
            break
    return view
