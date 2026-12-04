"""The archify plugin: its types, skin, group tones, and use of the shared engine."""

from __future__ import annotations

import itertools
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

PLUGINS = Path(__file__).resolve().parents[1] / "examples/plugins"
for name in ("uml-mcp-plugin-stack-diagram", "uml-mcp-plugin-archify"):
    path = str(PLUGINS / name / "src")
    if path not in sys.path:
        sys.path.insert(0, path)

from uml_mcp_plugin_archify import ArchifyRenderer
from uml_mcp_plugin_archify.samples import ARCHITECTURE, WORKFLOW, WORKFLOW_TEMPLATE
from uml_mcp_plugin_archify.skin import STYLE_TONE, ArchifySkin
from uml_mcp_plugin_stack_diagram.layout import label_box, layout, segment_rect

TYPES = ("archify_architecture", "archify_workflow")
ALL_TYPES = (*TYPES, "archify_sequence")


def variant(base: str, **changes) -> str:
    return json.dumps({**json.loads(base), **changes})


def test_registers_both_types():
    renderer = ArchifyRenderer()
    assert set(renderer.diagram_types) == set(ALL_TYPES)
    assert all(
        t.security_profile == "sandboxed" for t in renderer.diagram_types.values()
    )


@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize("source", [ARCHITECTURE, WORKFLOW, WORKFLOW_TEMPLATE])
@pytest.mark.parametrize("theme", ["dark", "light"])
@pytest.mark.parametrize("fmt", ["svg", "html"])
def test_renders(dtype, source, theme, fmt):
    out = ArchifyRenderer().render(dtype, variant(source, theme=theme), fmt)
    if fmt == "svg":
        ET.fromstring(out.content)
        assert b"<script" not in out.content
    else:
        assert b"data-theme" in out.content


def test_workflow_defaults_to_top_down_and_architecture_to_left_right():
    renderer = ArchifyRenderer()
    plain = json.dumps(
        {"nodes": [{"id": "a"}, {"id": "b"}], "edges": [{"from": "a", "to": "b"}]}
    )

    def centres(dtype):
        spec = renderer._parse(dtype, plain)
        lay = layout(spec, renderer.skin.metrics)
        return {p.node.id: p.rect for p in lay.nodes}

    arch = centres("archify_architecture")
    flow = centres("archify_workflow")
    assert arch["b"][0] > arch["a"][0] and arch["b"][1] == arch["a"][1]
    assert flow["b"][1] > flow["a"][1] and flow["b"][0] == flow["a"][0]


def test_group_styles_colour_the_groups_and_their_nodes():
    svg = (
        ArchifyRenderer()
        .render("archify_architecture", ARCHITECTURE, "svg")
        .content.decode()
    )
    for tone in {
        STYLE_TONE[s] for s in ("security", "backend", "bus", "database", "frontend")
    }:
        assert f"t-{tone}" in svg
    assert "stroke-dasharray:6 5" in svg  # dashed containers
    # a node inherits the tone of its group: Auth Service sits in the red security group
    assert 'class="card t-red"' in svg


def test_unknown_group_style_is_rejected():
    source = json.dumps(
        {"nodes": [{"id": "a"}], "groups": [{"id": "g", "style": "stack-vendor"}]}
    )
    errors = ArchifyRenderer().validate("archify_architecture", source)
    assert errors and "style must be one of" in errors[0]


def test_interaction_features_match_what_the_page_does():
    types = ArchifyRenderer().diagram_types
    for dtype in ALL_TYPES:
        features = types[dtype].interaction_features
        for word in ("zoom", "pan", "fit", "hide", "hover", "screenshot", "export"):
            assert word in features, (dtype, word)
    assert "collapse" in types["archify_architecture"].interaction_features
    assert "collapse" not in types["archify_sequence"].interaction_features


def _hits(a, b) -> bool:
    return (
        a[0] < b[0] + b[2]
        and b[0] < a[0] + a[2]
        and a[1] < b[1] + b[3]
        and b[1] < a[1] + a[3]
    )


@pytest.mark.parametrize("direction", ["LR", "RL", "TB", "BT"])
@pytest.mark.parametrize("dtype", TYPES)
@pytest.mark.parametrize("source", [ARCHITECTURE, WORKFLOW, WORKFLOW_TEMPLATE])
def test_edge_labels_never_overlap_nodes_titles_lines_or_labels(
    source, dtype, direction
):
    renderer = ArchifyRenderer()
    spec = renderer._parse(dtype, variant(source, direction=direction))
    lay = layout(spec, renderer.skin.metrics)
    head = renderer.skin.metrics.head
    labels = [(r, label_box(r.label, r.edge.label)) for r in lay.routes if r.label]
    assert len(labels) == sum(1 for e in spec.edges if e.label)
    for i, (route, box) in enumerate(labels):
        name = f"label {route.edge.label!r}"
        for placed in lay.nodes:
            assert not _hits(box, placed.rect), f"{name} covers {placed.node.id}"
        for b in lay.boxes:
            title = (
                b.rect[0],
                b.rect[1],
                min(b.rect[2], len(b.group.name) * 7.8 + 40),
                head,
            )
            assert not _hits(box, title), f"{name} covers the title of {b.group.name}"
        for other, other_box in labels[i + 1 :]:
            assert not _hits(box, other_box), f"{name} covers {other.edge.label!r}"
        for other in lay.routes:
            for a, b in itertools.pairwise(other.points):
                assert not _hits(box, segment_rect(a, b, 0.75)), (
                    f"{name} crosses {other.edge.source}->{other.edge.target}"
                )


def test_palettes_match():
    assert set(ArchifySkin.palettes["dark"]) == set(ArchifySkin.palettes["light"])
