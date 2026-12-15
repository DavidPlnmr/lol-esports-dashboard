"""Team colors (provided by GRID) made readable and distinct on the dark theme."""

from __future__ import annotations

from lolboard import queries
from lolboard.charts import PALETTE

MIN_LUMINANCE = 0.40  # below this, the color gets lost on the dark background: lighten it
MIN_DISTANCE = 90  # minimum RGB distance between two teams displayed together


def _rgb(color: str) -> tuple[int, int, int]:
    c = color.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _hex(rgb: tuple[float, ...]) -> str:
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, round(v))) for v in rgb))


def _luminance(rgb: tuple[int, int, int]) -> float:
    r, g, b = rgb
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def _distance(a: str, b: str) -> float:
    return sum((x - y) ** 2 for x, y in zip(_rgb(a), _rgb(b), strict=True)) ** 0.5


def readable(color: str) -> str:
    """Lightens (blends with white) a color too dark for the dashboard background."""
    rgb = _rgb(color)
    lum = _luminance(rgb)
    if lum >= MIN_LUMINANCE:
        return color
    k = min(1.0, (MIN_LUMINANCE - lum) / (1 - lum) + 0.05)
    return _hex(tuple(v + (255 - v) * k for v in rgb))


def _valid(color) -> bool:
    return isinstance(color, str) and len(color) == 7 and color.startswith("#")


def distinct_colors(team_ids: list[str | None]) -> list[str]:
    """One color per team: GRID's if usable, otherwise (or if too close to another) the default palette."""
    meta = queries.team_meta()["color"]
    out: list[str] = []
    spare = iter(PALETTE)
    for tid in team_ids:
        raw = meta.get(tid) if tid in meta.index else None
        color = readable(raw) if _valid(raw) else None
        if color is None or any(_distance(color, o) < MIN_DISTANCE for o in out):
            color = next(c for c in spare if all(_distance(c, o) >= MIN_DISTANCE for o in out))
        out.append(color)
    return out
