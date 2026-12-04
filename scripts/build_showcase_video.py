"""Build the README showcase video: every diagram type UML-MCP renders, one after another.

Reads the gallery images (``docs/assets/kroki``, ``docs/assets/interactive`` and
``docs/assets/diagram-design``, including its ``dark`` folder), so regenerate those first::

    uv run python scripts/build_kroki_gallery.py
    uv run python scripts/build_interactive_gallery.py
    uv run python scripts/build_showcase_video.py

Writes ``docs/assets/diagram-types-showcase.{mp4,gif,png}``: a 1280x720 H.264 video (needs
``ffmpeg`` on ``PATH``), a smaller and faster animated GIF for the README, and a poster.
"""

from __future__ import annotations

import importlib
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for source in (ROOT / "examples/plugins").glob("*/src"):
    sys.path.insert(0, str(source))

from mcp_core.core.config import MCP_SETTINGS

ASSETS = ROOT / "docs/assets"
OUT = ASSETS / "diagram-types-showcase"
SIZE = (1280, 720)
GIF_WIDTH = 640

# The diagram-design house palette (style-guide.md), light and dark skins.
PAPER, PAPER_2, INK, MUTED, RULE, ACCENT = (
    "#f5f5f5",
    "#ececec",
    "#2d3142",
    "#4f5d75",
    "#d9dadd",
    "#bf4520",
)
DARK_PAPER, DARK_INK, DARK_MUTED, DARK_ACCENT = (
    "#2d3142",
    "#f5f5f5",
    "#bfc0c0",
    "#f08a59",
)

# Seconds on screen: (video, gif).
INTRO, SECTION, DIAGRAM, GRID, OUTRO = (
    (3.0, 2.0),
    (1.6, 1.2),
    (1.2, 0.6),
    (1.6, 1.0),
    (3.0, 2.5),
)

INTERACTIVE = (
    ("d3", "D3Renderer"),
    ("stack_diagram", "StackDiagramRenderer"),
    ("archify", "ArchifyRenderer"),
    ("llm_visualizer", "LLMVisualizerRenderer"),
    ("schema", "SchemaRenderer"),
    ("deps", "DepsRenderer"),
    ("statechart", "StatechartRenderer"),
    ("trace", "TraceRenderer"),
    ("c4", "C4Renderer"),
    ("timeline", "TimelineRenderer"),
)

_FONTS = {
    "sans": ("segoeui.ttf", "SFNS.ttf", "Helvetica.ttc", "DejaVuSans.ttf"),
    "bold": ("seguisb.ttf", "SFNS.ttf", "Helvetica.ttc", "DejaVuSans-Bold.ttf"),
    "serif": ("georgia.ttf", "Georgia.ttf", "Times.ttc", "DejaVuSerif.ttf"),
    "mono": ("consola.ttf", "Menlo.ttc", "DejaVuSansMono.ttf"),
}
_FONT_DIRS = (
    Path("C:/Windows/Fonts"),
    Path("/System/Library/Fonts"),
    Path("/System/Library/Fonts/Supplemental"),
    Path("/Library/Fonts"),
    Path("/usr/share/fonts/truetype/dejavu"),
)


@dataclass(frozen=True)
class Diagram:
    family: str
    name: str
    caption: str
    image: Path


@cache
def font(kind: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in _FONTS[kind]:
        for folder in _FONT_DIRS:
            if (folder / name).exists():
                return ImageFont.truetype(str(folder / name), size)
    return ImageFont.load_default(size)


def short(text: str, limit: int = 96) -> str:
    text = " ".join(text.split()).split(". ")[0].rstrip(".")
    return text if len(text) <= limit else text[: limit - 1].rstrip(" ,;:") + "…"


def diagrams() -> list[Diagram]:
    found: list[Diagram] = []
    for name, cfg in MCP_SETTINGS.diagram_types.items():
        image = ASSETS / "kroki" / f"{name}.png"
        if image.exists():
            found.append(Diagram("Kroki", name, short(cfg.description), image))
    for module, class_name in INTERACTIVE:
        renderer = getattr(
            importlib.import_module(f"uml_mcp_plugin_{module}"), class_name
        )()
        for name, spec in renderer.diagram_types.items():
            image = ASSETS / "interactive" / f"{name}.png"
            found.append(Diagram("Interactive", name, short(spec.description), image))
    from uml_mcp_plugin_diagram_design import DiagramDesignRenderer, catalog

    design = DiagramDesignRenderer()
    uses = {
        f"design_{k.replace('-', '_')}": v["use"] for k, v in catalog()["types"].items()
    }
    for name in design.diagram_types:
        image = ASSETS / "diagram-design" / f"{name}.png"
        caption = short(f"{design.labels[name]}: {uses[name]}")
        found.append(Diagram("Diagram Design", name, caption, image))
    missing = [d.image for d in found if not d.image.exists()]
    if missing:
        raise SystemExit(
            f"Missing gallery images, regenerate them first: {missing[:3]}"
        )
    return found


def canvas(background: str = PAPER) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", SIZE, background)
    return image, ImageDraw.Draw(image)


def centered(draw: ImageDraw.ImageDraw, y: int, text: str, face, fill: str) -> None:
    width = draw.textlength(text, font=face)
    draw.text(((SIZE[0] - width) / 2, y), text, font=face, fill=fill)


def eyebrow(
    draw: ImageDraw.ImageDraw, xy: tuple[int, int], label: str, suffix: str, fill: str
) -> None:
    """A letter-spaced uppercase label, then a plain suffix such as a counter."""
    face = font("mono", 13)
    spaced = " ".join(label.upper()) + "   "
    draw.text(xy, spaced, font=face, fill=fill)
    draw.text(
        (xy[0] + draw.textlength(spaced, font=face), xy[1]),
        suffix,
        font=face,
        fill=fill,
    )


def fit(image: Image.Image, box: tuple[int, int]) -> Image.Image:
    # Never more than 2x: small Kroki PNGs blur when blown up to the full card.
    scale = min(box[0] / image.width, box[1] / image.height, 2.0)
    size = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
    return image.resize(size, Image.Resampling.LANCZOS)


def intro(counts: dict[str, int]) -> Image.Image:
    image, draw = canvas()
    total = sum(counts.values())
    centered(draw, 214, "U M L - M C P", font("mono", 18), ACCENT)
    centered(
        draw, 252, f"{total} diagram types, one MCP server", font("serif", 58), INK
    )
    parts = " · ".join(f"{n} {family}" for family, n in counts.items())
    centered(draw, 344, parts, font("sans", 26), MUTED)
    draw.line((560, 410, 720, 410), fill=RULE, width=1)
    centered(
        draw,
        436,
        "Every example below was rendered by UML-MCP.",
        font("sans", 20),
        MUTED,
    )
    return image


def section(index: int, family: str, count: int, blurb: str) -> Image.Image:
    image, draw = canvas()
    centered(draw, 250, f"PART {index} OF 3", font("mono", 16), ACCENT)
    centered(draw, 284, f"{family}", font("serif", 64), INK)
    centered(draw, 378, f"{count} types · {blurb}", font("sans", 24), MUTED)
    return image


def slide(
    diagram: Diagram, position: int, total: int, in_family: tuple[int, int]
) -> Image.Image:
    image, draw = canvas()
    draw.rectangle((0, 0, round(SIZE[0] * position / total), 4), fill=ACCENT)
    eyebrow(draw, (48, 26), diagram.family, f"{in_family[0]} / {in_family[1]}", MUTED)
    counter = f"{position} / {total}"
    face = font("mono", 15)
    draw.text(
        (SIZE[0] - 48 - draw.textlength(counter, font=face), 26),
        counter,
        font=face,
        fill=MUTED,
    )

    card = (48, 60, SIZE[0] - 48, 590)
    draw.rounded_rectangle(card, radius=10, fill="#ffffff", outline=RULE)
    picture = fit(
        Image.open(diagram.image).convert("RGB"),
        (card[2] - card[0] - 32, card[3] - card[1] - 32),
    )
    image.paste(
        picture,
        (
            card[0] + (card[2] - card[0] - picture.width) // 2,
            card[1] + (card[3] - card[1] - picture.height) // 2,
        ),
    )
    draw.text((48, 608), diagram.name, font=font("mono", 30), fill=INK)
    draw.text((48, 656), diagram.caption, font=font("sans", 20), fill=MUTED)
    return image


def dark_grid(page: list[Diagram], number: int, pages: int) -> Image.Image:
    image, draw = canvas(DARK_PAPER)
    eyebrow(
        draw, (48, 26), "Diagram Design · dark skin", f"{number} / {pages}", DARK_MUTED
    )
    columns, cell, gap, top = 3, (376, 300), 18, 64
    for index, diagram in enumerate(page):
        x = 48 + (index % columns) * (cell[0] + gap)
        y = top + (index // columns) * (cell[1] + gap)
        dark_png = diagram.image.parent / "dark" / diagram.image.name
        picture = fit(Image.open(dark_png).convert("RGB"), (cell[0], cell[1] - 34))
        image.paste(picture, (x + (cell[0] - picture.width) // 2, y))
        draw.text(
            (x, y + cell[1] - 28), diagram.name, font=font("mono", 15), fill=DARK_INK
        )
    return image


def outro(total: int) -> Image.Image:
    image, draw = canvas(DARK_PAPER)
    centered(
        draw, 240, f"{total} TYPES · LIGHT AND DARK", font("mono", 16), DARK_ACCENT
    )
    centered(draw, 276, "github.com/antoinebou12/uml-mcp", font("serif", 56), DARK_INK)
    centered(
        draw,
        368,
        "Kroki, interactive plugins and diagram-design editorial SVGs",
        font("sans", 24),
        DARK_MUTED,
    )
    return image


def frames() -> list[tuple[Image.Image, tuple[float, float]]]:
    items = diagrams()
    families: dict[str, list[Diagram]] = {}
    for diagram in items:
        families.setdefault(diagram.family, []).append(diagram)
    counts = {family: len(group) for family, group in families.items()}
    blurbs = {
        "Kroki": "UML, Mermaid, D2, Graphviz, C4, BPMN, ERD, TikZ...",
        "Interactive": "cloud, architecture, LLM, schema, statecharts, traces...",
        "Diagram Design": "editorial SVG in the diagram-design house style",
    }
    out: list[tuple[Image.Image, tuple[float, float]]] = [(intro(counts), INTRO)]
    position = 0
    for number, (family, group) in enumerate(families.items(), start=1):
        out.append((section(number, family, len(group), blurbs[family]), SECTION))
        for index, diagram in enumerate(group, start=1):
            position += 1
            out.append(
                (slide(diagram, position, len(items), (index, len(group))), DIAGRAM)
            )
    design = families["Diagram Design"]
    pages = [design[i : i + 6] for i in range(0, len(design), 6)]
    for number, page in enumerate(pages, start=1):
        out.append((dark_grid(page, number, len(pages)), GRID))
    out.append((outro(len(items)), OUTRO))
    return out


def write_video(
    stills: list[tuple[Image.Image, tuple[float, float]]], target: Path
) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg is not on PATH; it is needed for the MP4")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        lines: list[str] = []
        for index, (still, (seconds, _)) in enumerate(stills):
            path = folder / f"{index:04d}.png"
            still.save(path)
            lines += [f"file '{path.as_posix()}'", f"duration {seconds}"]
        lines.append(lines[-2])  # the concat demuxer drops the last duration otherwise
        playlist = folder / "list.txt"
        playlist.write_text("\n".join(lines) + "\n", encoding="utf-8")
        subprocess.run(
            [
                ffmpeg, "-y", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", str(playlist),
                "-vf", "fps=30,format=yuv420p",
                "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-tune", "stillimage",
                "-movflags", "+faststart", str(target),
            ],
            check=True,
        )  # fmt: skip


def write_gif(
    stills: list[tuple[Image.Image, tuple[float, float]]], target: Path
) -> None:
    height = round(SIZE[1] * GIF_WIDTH / SIZE[0])
    small = [
        still.resize((GIF_WIDTH, height), Image.Resampling.LANCZOS).quantize(
            colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE
        )
        for still, _ in stills
    ]
    small[0].save(
        target,
        save_all=True,
        append_images=small[1:],
        duration=[round(gif * 1000) for _, (_, gif) in stills],
        loop=0,
        optimize=True,
        disposal=1,
    )


def main() -> None:
    stills = frames()
    write_video(stills, OUT.with_suffix(".mp4"))
    write_gif(stills, OUT.with_suffix(".gif"))
    stills[0][0].save(OUT.with_suffix(".png"), optimize=True)
    for suffix in (".mp4", ".gif", ".png"):
        path = OUT.with_suffix(suffix)
        print(
            f"{path.relative_to(ROOT).as_posix()}  {path.stat().st_size / 1e6:.1f} MB"
        )
    video = sum(video for _, (video, _) in stills)
    gif = sum(gif for _, (_, gif) in stills)
    print(f"{len(stills)} stills, video {video:.0f}s, gif {gif:.0f}s")


if __name__ == "__main__":
    main()
