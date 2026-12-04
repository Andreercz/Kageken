"""Resolution-independent drawing.

The game logic and all layout code work in *logical* units (the classic
960x540 screen from :mod:`src.game.settings`). Surfaces, however, may hold
more pixels: on a Retina/HiDPI display every logical unit is ``SCALE`` real
pixels wide. The functions in this module take logical coordinates and draw
at full pixel resolution, so everything stays sharp.

Rules:
    * Every surface used for rendering is in pixels (create it with
      :func:`surface`).
    * Every coordinate, size and line width passed here is logical.
    * Text comes from :class:`Font`; :class:`Text` reports logical sizes.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import pygame

Point = tuple[float, float]
ColorLike = Any
RectLike = pygame.Rect | Sequence[float]

SCALE: float = 1


def set_scale(scale: float) -> None:
    """Set how many pixels one logical unit has (1 = classic, 2 = Retina)."""
    global SCALE
    SCALE = scale


@contextmanager
def render_scale(scale: float) -> Iterator[None]:
    """Temporarily draw at another scale (e.g. supersampling static art)."""
    old = SCALE
    set_scale(scale)
    try:
        yield
    finally:
        set_scale(old)


# --- conversions ---------------------------------------------------------------------
def px(value: float) -> int:
    """Logical length -> pixels (rounded)."""
    return round(value * SCALE)


def width_px(width: float) -> int:
    """Line width in pixels; never 0 for a non-zero logical width."""
    return 0 if width <= 0 else max(1, round(width * SCALE))


def pt(p: Sequence[float]) -> tuple[float, float]:
    """Logical point -> pixel point."""
    return p[0] * SCALE, p[1] * SCALE


def rect_px(r: RectLike) -> pygame.Rect:
    """Logical rectangle -> pixel rectangle (edges are rounded, not sizes)."""
    x, y, w, h = (r.x, r.y, r.w, r.h) if isinstance(r, pygame.Rect) else r
    left, top = round(x * SCALE), round(y * SCALE)
    return pygame.Rect(left, top, round((x + w) * SCALE) - left, round((y + h) * SCALE) - top)


def surface(size: Sequence[float], alpha: bool = False) -> pygame.Surface:
    """New pixel surface for a logical ``size``."""
    dims = (max(1, px(size[0])), max(1, px(size[1])))
    if alpha:
        return pygame.Surface(dims, pygame.SRCALPHA)
    return pygame.Surface(dims)


def logical_size(surf: pygame.Surface) -> tuple[int, int]:
    """Logical size of a pixel surface."""
    w, h = surf.get_size()
    return round(w / SCALE), round(h / SCALE)


# --- shapes ------------------------------------------------------------------------
def line(surf: pygame.Surface, color: ColorLike, start: Sequence[float],
         end: Sequence[float], width: float = 1) -> None:
    pygame.draw.line(surf, color, pt(start), pt(end), width_px(width))


def lines(surf: pygame.Surface, color: ColorLike, closed: bool,
          points: Sequence[Sequence[float]], width: float = 1) -> None:
    pygame.draw.lines(surf, color, closed, [pt(p) for p in points], width_px(width))


def circle(surf: pygame.Surface, color: ColorLike, center: Sequence[float],
           radius: float, width: float = 0) -> None:
    pygame.draw.circle(surf, color, pt(center), radius * SCALE, width_px(width))


def rect(surf: pygame.Surface, color: ColorLike, r: RectLike, width: float = 0,
         border_radius: float = 0) -> None:
    pygame.draw.rect(surf, color, rect_px(r), width_px(width),
                     border_radius=px(border_radius) if border_radius else -1)


def ellipse(surf: pygame.Surface, color: ColorLike, r: RectLike, width: float = 0) -> None:
    pygame.draw.ellipse(surf, color, rect_px(r), width_px(width))


def polygon(surf: pygame.Surface, color: ColorLike, points: Sequence[Sequence[float]],
            width: float = 0) -> None:
    pygame.draw.polygon(surf, color, [pt(p) for p in points], width_px(width))


def arc(surf: pygame.Surface, color: ColorLike, r: RectLike, start_angle: float,
        stop_angle: float, width: float = 1) -> None:
    pygame.draw.arc(surf, color, rect_px(r), start_angle, stop_angle, width_px(width))


# --- text ------------------------------------------------------------------------
class Text:
    """Rendered text: a pixel image plus its size in logical units."""

    def __init__(self, image: pygame.Surface) -> None:
        self.image = image
        self.width = math.ceil(image.get_width() / SCALE)
        self.height = math.ceil(image.get_height() / SCALE)

    def get_width(self) -> int:
        return self.width

    def get_height(self) -> int:
        return self.height

    def get_size(self) -> tuple[int, int]:
        return self.width, self.height

    def get_rect(self, **anchor: Any) -> pygame.Rect:
        """Logical rectangle, e.g. ``get_rect(center=(480, 100))``."""
        r = pygame.Rect(0, 0, self.width, self.height)
        for key, value in anchor.items():
            setattr(r, key, value)
        return r


class Font:
    """A font of a logical point size, rendered at full pixel resolution."""

    CACHE_SIZE = 256

    def __init__(self, font: pygame.font.Font) -> None:
        self.font = font
        self._cache: dict[tuple[str, bool, tuple[int, ...]], Text] = {}
        self.derived: dict[tuple[object, ...], pygame.Surface] = {}  # e.g. outlined text

    @classmethod
    def default(cls, size: float) -> Font:
        """pygame's built-in font."""
        return cls(pygame.font.Font(None, max(1, px(size))))

    @classmethod
    def system(cls, names: str, size: float, bold: bool = False) -> Font:
        """First available system font from a comma-separated list."""
        return cls(pygame.font.SysFont(names, max(1, px(size)), bold=bold))

    def render(self, text: str, antialias: bool, color: ColorLike) -> Text:
        """Render text (cached: menus redraw the same labels every frame)."""
        key = (text, antialias, tuple(pygame.Color(color)))
        cached = self._cache.get(key)
        if cached is None:
            if len(self._cache) >= self.CACHE_SIZE:
                self._cache.clear()
            cached = Text(self.font.render(text, antialias, color))
            self._cache[key] = cached
        return cached

    def size(self, text: str) -> tuple[int, int]:
        """Logical size the text would have."""
        w, h = self.font.size(text)
        return math.ceil(w / SCALE), math.ceil(h / SCALE)

    def metrics(self, text: str) -> list[tuple[int, int, int, int, int]] | None:
        return self.font.metrics(text)  # type: ignore[return-value]


# --- blitting ------------------------------------------------------------------------
def blit(dst: pygame.Surface, src: pygame.Surface | Text, pos: pygame.Rect | Sequence[float],
         special_flags: int = 0) -> None:
    """Blit a pixel surface or :class:`Text` at a logical position."""
    image = src.image if isinstance(src, Text) else src
    x, y = (pos.x, pos.y) if isinstance(pos, pygame.Rect) else (pos[0], pos[1])
    dst.blit(image, (round(x * SCALE), round(y * SCALE)), special_flags=special_flags)


_overlays: dict[tuple[tuple[int, int], tuple[int, int, int, int]], pygame.Surface] = {}


def dim(surf: pygame.Surface, alpha: int, color: tuple[int, int, int] = (5, 3, 10)) -> None:
    """Darken the whole surface with a translucent colour (cached overlay)."""
    key = (surf.get_size(), (*color, alpha))
    overlay = _overlays.get(key)
    if overlay is None:
        overlay = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        overlay.fill((*color, alpha))
        if len(_overlays) > 16:
            _overlays.clear()
        _overlays[key] = overlay
    surf.blit(overlay, (0, 0))
