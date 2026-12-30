"""Large diagrams stay quick, and their arrows still go around the boxes.

Nothing here reads a clock, which would be flaky on a busy machine: the tests count the
work (grid points looked at, scans of the installed packages) instead.
"""

from __future__ import annotations

import json
import random
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from uml_mcp_plugin_d3 import force, layout, router
from uml_mcp_plugin_schema.layout import Router as SchemaRouter
from uml_mcp_plugin_statechart import router as state_router

from mcp_core.plugins import loader
from tests.fixtures_d3 import D3_SRC
from tests.test_plugin_d3_routing_quality import quality


def crowded(nodes: int, links: int, groups: int) -> str:
    rng = random.Random(7)
    ends = [(max(0, i - rng.randint(1, 8)), i) for i in range(1, nodes)]
    while len(ends) < links:
        a, b = sorted(rng.sample(range(nodes), 2))
        ends.append((a, b))
    return json.dumps(
        {
            "title": "Crowded",
            "groups": [{"id": f"g{i}", "label": f"Group {i}"} for i in range(groups)],
            "nodes": [
                {"id": f"n{i}", "label": f"Service {i}", "group": f"g{i % groups}"}
                for i in range(nodes)
            ],
            "links": [{"source": f"n{a}", "target": f"n{b}"} for a, b in ends],
        }
    )


@pytest.fixture
def grids(monkeypatch) -> list[router.Grid]:
    """Every grid the D3 layout creates."""
    made: list[router.Grid] = []

    class Recorded(router.Grid):
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            made.append(self)

    monkeypatch.setattr(layout, "Grid", Recorded)
    return made


def test_a_crowded_architecture_is_quick_and_no_arrow_crosses_a_box(grids) -> None:
    """60 boxes used to expand 780,000 grid points and draw 16 runs through boxes."""
    found = quality("d3_architecture", crowded(60, 90, 6))
    assert found["through"] == 0
    assert found["labels"] == 0
    assert found["near"] < 5_000  # the arrows still keep their distance
    assert max(g.spent for g in grids) < 200_000


def test_normal_diagrams_never_leave_the_optimal_pass(grids, monkeypatch) -> None:
    from uml_mcp_plugin_d3.samples import SAMPLES

    monkeypatch.setattr(router, "PASSES", router.PASSES[:1])
    for dtype in ("d3_architecture", "d3_topology"):
        assert quality(dtype, SAMPLES[dtype][0])["through"] == 0
    budget = router.PASSES[0][2]
    assert budget is not None and max(g.spent for g in grids) < budget


def test_a_later_pass_finds_the_way_when_the_first_gives_up(monkeypatch) -> None:
    left, wall, right = (0, 0, 100, 40), (200, -900, 40, 1840), (400, 0, 100, 40)
    points = {}
    for name, passes in {
        "cheapest": ((60_000, 4, None),),
        "stops early": ((20, 4, None),),
        "carries on": ((20, 4, None), (60_000, 12, None)),
    }.items():
        monkeypatch.setattr(router, "PASSES", passes)
        grid = router.Grid([left, wall, right])
        points[name] = router.route(grid, (100, 20), 0, (400, 20), 2)

    def highest(name: str) -> float:
        return max(abs(y) for _x, y in points[name])

    assert highest("stops early") < 900  # the plain line, straight through the wall
    assert highest("carries on") > 900  # around it
    assert highest("cheapest") > 900


def test_a_big_diagram_skips_the_slow_passes() -> None:
    grid = router.Grid([(0, 0, 100, 40), (400, 0, 100, 40)])
    grid.spent = 10**9
    points = router.route(grid, (100, 20), 0, (400, 20), 2)
    assert points[0] == (100, 20) and points[-1] == (400, 20)


def _scene() -> tuple[list[list[int]], list[list]]:
    """A grid of boxes with enough arrows to need all three passes."""
    rng = random.Random(3)
    boxes = [[c * 170, r * 110, 110, 50] for r in range(12) for c in range(12)]
    arrows = []
    for _ in range(130):
        a, b = rng.sample(boxes, 2)
        arrows.append([[a[0] + 110, a[1] + 20], 0, [b[0], b[1] + 20], 2])
    return boxes, arrows


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node to run router.js")
def test_the_browser_router_agrees_on_a_crowded_diagram(tmp_path: Path) -> None:
    boxes, arrows = _scene()
    runner = tmp_path / "run.js"
    runner.write_text(
        "const R = require(process.argv[2]);"
        "const s = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
        "const g = new R.Grid(s.boxes);"
        "const routes = s.arrows.map(e => R.route(g, e[0], e[1], e[2], e[3]));"
        "process.stdout.write(JSON.stringify({ routes, spent: g.spent }));",
        encoding="utf-8",
    )
    done = subprocess.run(
        ["node", str(runner), str(D3_SRC / "uml_mcp_plugin_d3/assets/router.js")],
        input=json.dumps({"boxes": boxes, "arrows": arrows}),
        capture_output=True,
        text=True,
        check=True,
    )
    js = json.loads(done.stdout)
    grid = router.Grid([tuple(b) for b in boxes])
    py = [
        [list(p) for p in router.route(grid, tuple(a), ad, tuple(b), bd)]
        for a, ad, b, bd in arrows
    ]
    budget = router.PASSES[1][2]  # past it, only the last pass is left
    assert budget is not None and grid.spent > budget
    assert js == {"routes": py, "spent": grid.spent}


def test_the_state_machine_router_is_the_same_search() -> None:
    """The two plugins install separately, so each carries a copy: keep them equal."""
    assert state_router.PASSES == router.PASSES
    boxes, arrows = _scene()
    routes = []
    modules: list[Any] = [router, state_router]
    for module in modules:
        grid = module.Grid([tuple(b) for b in boxes])
        routes.append(
            [
                module.route(grid, tuple(a), ad, tuple(b), bd)
                for a, ad, b, bd in arrows[:25]
            ]
        )
    assert routes[0] == routes[1]


def test_schema_crowding_matches_a_plain_scan() -> None:
    """The lane index must find exactly the runs that a scan of all of them finds."""
    rng = random.Random(5)
    lanes = SchemaRouter([])
    runs = []
    for _ in range(300):
        at, a, b = rng.uniform(-60, 60), rng.uniform(0, 300), rng.uniform(0, 300)
        vertical = rng.random() < 0.5
        runs.append((vertical, at, min(a, b), max(a, b)))
        lanes._claim([(at, a), (at, b)] if vertical else [(a, at), (b, at)])
    for vertical, at, lo, hi in runs[:80]:
        at += rng.uniform(-6, 6)
        expected = sum(
            120
            for v, other, a, b in runs
            if v == vertical and abs(other - at) < 5 and a < hi and lo < b
        )
        probe = [(at, lo), (at, hi)] if vertical else [(lo, at), (hi, at)]
        assert lanes._crowding(probe) == expected


def test_force_labels_pick_the_least_crowded_spot() -> None:
    """Stopping a count early must not change which spot wins."""
    rng = random.Random(9)
    nodes = [
        {"x": rng.uniform(0, 500), "y": rng.uniform(0, 400), "r": 18, "cw": 60}
        for _ in range(24)
    ]
    ends = [rng.sample(range(24), 2) for _ in range(40)]
    links = [{"a": a, "b": b, "w": 40} for a, b in ends]
    spots = force.place_link_labels(nodes, links)
    # by hand for the first label, which is placed before any other label exists
    alone = force.place_link_labels(
        nodes, [links[0], *({**k, "w": 0} for k in links[1:])]
    )
    a, b = nodes[ends[0][0]], nodes[ends[0][1]]
    dx, dy = b["x"] - a["x"], b["y"] - a["y"]
    length = (dx * dx + dy * dy) ** 0.5
    w, h = 40 + 2 * force.LABEL_PAD, force.LABEL_H
    step = abs(dy / length) * w / 2 + abs(dx / length) * h / 2 + 2
    counts = {}
    for si, side in enumerate(force.LABEL_SIDES):
        for ti, t in enumerate(force.LABEL_TS):
            x = a["x"] + dx * t - dy / length * step * side
            y = a["y"] + dy * t + dx / length * step * side
            rect = (x - w / 2, y - h / 2, w, h)
            counts[(ti, si)] = (
                sum(
                    force._circle_meets(n["x"], n["y"], n["r"] + 2, rect) for n in nodes
                )
                + sum(
                    force._rects_meet(
                        force.caption_rect(n["x"], n["y"], n["r"], n["cw"]), rect
                    )
                    for n in nodes
                )
                + sum(
                    force.segment_meets(
                        (nodes[p]["x"], nodes[p]["y"], nodes[q]["x"], nodes[q]["y"]),
                        rect,
                    )
                    for p, q in ends[1:]
                )
            )
    assert alone[0] is not None
    assert counts[alone[0][2:]] == min(counts.values())
    assert all(spot is not None for spot in spots)


def test_loading_plugins_reads_the_installed_packages_once_per_group(
    monkeypatch,
) -> None:
    scans: list[str] = []
    real = loader.entry_points

    def counted(group: str):
        scans.append(group)
        return real(group)

    monkeypatch.setattr(loader, "entry_points", counted)
    loader.discover()
    found = loader._discover()
    assert sorted(set(scans)) == sorted({loader.TOOLS_GROUP, loader.RENDERERS_GROUP})
    assert len(scans) == 4  # two calls, two groups each, however many plugins there are
    assert len(found) > 5
    assert all(ep.name == status.name for status, ep in found)
