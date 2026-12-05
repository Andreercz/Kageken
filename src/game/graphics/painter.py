"""Low-level drawing on a fighter's supersampled canvas.

All coordinates are *local body units* (origin between the feet, y down);
the painter converts them to canvas pixels. Shapes have a thin dark outline
and three tones: shadow, base colour and a soft highlight towards the
light. Limbs can follow an anatomical width profile (muscles, joints).

Merging several shapes into one silhouette (e.g. skull + jaw, hair + bangs)
works by drawing all outlines first (``stroke_*``) and the fills afterwards,
so no outline seams remain inside the silhouette.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import pygame

from src.game.graphics.looks import Color, shade

Point = tuple[float, float]
# Width profile of a limb: (t along the bone 0..1, half width on the +normal
# side, half width on the -normal side) in body units.
Profile = Sequence[tuple[float, float, float]]

OUTLINE = 0.9        # outline thickness in body units
SHADOW = 0.7         # brightness of the shadow tone
LIT_SHIFT = 0.24     # how far (in radii) the lit part is shifted towards the light
HIGHLIGHT_MIX = 0.16  # how much white goes into the highlight tone


class Painter:
    """Draws outlined, cel-shaded shapes onto a canvas."""

    def __init__(self, canvas: pygame.Surface, origin: Point, ss: float,
                 outline: Color) -> None:
        self.canvas = canvas
        self.origin = origin
        self.ss = ss
        self.outline = outline
        self.light: Point = (0.45, -0.89)

    def set_facing(self, facing: int) -> None:
        """The key light always comes from the front and above."""
        self.light = (0.45 * facing, -0.89)

    # --- conversion ---------------------------------------------------------------
    def p(self, q: Sequence[float]) -> tuple[float, float]:
        return (self.origin[0] + q[0]) * self.ss, (self.origin[1] + q[1]) * self.ss

    # --- raw shapes (pixel space) ---------------------------------------------------
    def _capsule_px(self, a: Point, b: Point, ra: float, rb: float, color: Color) -> None:
        """Filled tapered capsule between two local points (radii in units)."""
        pa, pb = self.p(a), self.p(b)
        s = self.ss
        pygame.draw.circle(self.canvas, color, pa, max(0.5, ra * s))
        pygame.draw.circle(self.canvas, color, pb, max(0.5, rb * s))
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]
        length = math.hypot(dx, dy)
        if length < 0.5:
            return
        nx, ny = -dy / length, dx / length
        pygame.draw.polygon(self.canvas, color, [
            (pa[0] + nx * ra * s, pa[1] + ny * ra * s),
            (pb[0] + nx * rb * s, pb[1] + ny * rb * s),
            (pb[0] - nx * rb * s, pb[1] - ny * rb * s),
            (pa[0] - nx * ra * s, pa[1] - ny * ra * s),
        ])

    # --- outlines -------------------------------------------------------------------
    def stroke_circle(self, c: Point, r: float) -> None:
        pygame.draw.circle(self.canvas, self.outline, self.p(c), (r + OUTLINE) * self.ss)

    def stroke_limb(self, a: Point, b: Point, wa: float, wb: float) -> None:
        self._capsule_px(a, b, wa / 2 + OUTLINE, wb / 2 + OUTLINE, self.outline)

    def stroke_poly(self, points: Sequence[Point]) -> None:
        pts = [self.p(q) for q in points]
        w = OUTLINE * self.ss
        pygame.draw.polygon(self.canvas, self.outline, pts)
        pygame.draw.lines(self.canvas, self.outline, True, pts, max(1, round(w * 2)))
        for q in pts:
            pygame.draw.circle(self.canvas, self.outline, q, w)

    # --- filled shapes --------------------------------------------------------------
    def circle(self, c: Point, r: float, color: Color, outline: bool = True,
               shaded: bool = False) -> None:
        if outline:
            self.stroke_circle(c, r)
        if not shaded:
            pygame.draw.circle(self.canvas, color, self.p(c), r * self.ss)
            return
        pygame.draw.circle(self.canvas, shade(color, SHADOW), self.p(c), r * self.ss)
        lit = (c[0] + self.light[0] * r * LIT_SHIFT, c[1] + self.light[1] * r * LIT_SHIFT)
        pygame.draw.circle(self.canvas, color, self.p(lit), r * (1 - LIT_SHIFT) * self.ss)
        top = (c[0] + self.light[0] * r * 0.45, c[1] + self.light[1] * r * 0.45)
        pygame.draw.circle(self.canvas, mix(color, (255, 255, 255), HIGHLIGHT_MIX),
                           self.p(top), r * 0.35 * self.ss)

    def limb(self, a: Point, b: Point, wa: float, wb: float, color: Color,
             outline: bool = True, shaded: bool = True) -> None:
        """Tapered limb from width ``wa`` at ``a`` to ``wb`` at ``b``."""
        self.limbs([(a, b, wa, wb)], color, outline, shaded)

    def limbs(self, segments: Sequence[tuple[Point, Point, float, float]], color: Color,
              outline: bool = True, shaded: bool = True) -> None:
        """Several limb segments drawn as one seamless shape (chains, hair)."""
        if outline:
            for a, b, wa, wb in segments:
                self.stroke_limb(a, b, wa, wb)
        if not shaded:
            for a, b, wa, wb in segments:
                self._capsule_px(a, b, wa / 2, wb / 2, color)
            return
        dark = shade(color, SHADOW)
        for a, b, wa, wb in segments:
            self._capsule_px(a, b, wa / 2, wb / 2, dark)
        lx, ly = self.light
        for a, b, wa, wb in segments:
            ra, rb = wa / 2, wb / 2
            self._capsule_px((a[0] + lx * ra * LIT_SHIFT, a[1] + ly * ra * LIT_SHIFT),
                             (b[0] + lx * rb * LIT_SHIFT, b[1] + ly * rb * LIT_SHIFT),
                             ra * (1 - LIT_SHIFT), rb * (1 - LIT_SHIFT), color)

    # --- anatomical limbs -----------------------------------------------------------
    def _profile_shape(self, a: Point, b: Point, profile: Profile, scale: float = 1.0,
                       grow: float = 0.0, shift: Point = (0.0, 0.0)
                       ) -> tuple[list[Point], list[tuple[Point, float]]]:
        """Polygon plus end caps (centre, radius) of a profiled limb (local units)."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy) or 1e-6
        ux, uy = dx / length, dy / length
        nx, ny = -uy, ux
        sx, sy = shift
        left, right = [], []
        for t, wp, wn in profile:
            cx, cy = a[0] + ux * length * t + sx, a[1] + uy * length * t + sy
            left.append((cx + nx * (wp * scale + grow), cy + ny * (wp * scale + grow)))
            right.append((cx - nx * (wn * scale + grow), cy - ny * (wn * scale + grow)))
        caps = []
        for t, wp, wn in (profile[0], profile[-1]):
            off = (wp - wn) / 2 * scale
            c = (a[0] + ux * length * t + nx * off + sx, a[1] + uy * length * t + ny * off + sy)
            caps.append((c, (wp + wn) / 2 * scale + grow))
        return left + right[::-1], caps

    def _fill_profile(self, segments: Sequence[tuple[Point, Point, Profile]], color: Color,
                      scale: float = 1.0, grow: float = 0.0, light: float = 0.0) -> None:
        for a, b, profile in segments:
            width = sum(wp + wn for _, wp, wn in profile) / (2 * len(profile))
            shift = (self.light[0] * width * light, self.light[1] * width * light)
            poly, caps = self._profile_shape(a, b, profile, scale, grow, shift)
            if len(poly) >= 3:
                pygame.draw.polygon(self.canvas, color, [self.p(q) for q in poly])
            for c, r in caps:
                pygame.draw.circle(self.canvas, color, self.p(c), max(0.5, r * self.ss))

    def shaped_limbs(self, segments: Sequence[tuple[Point, Point, Profile]], color: Color,
                     outline: bool = True, shaded: bool = True) -> None:
        """Limb chain following width profiles, drawn as one seamless shape."""
        if outline:
            self._fill_profile(segments, self.outline, grow=OUTLINE)
        if not shaded:
            self._fill_profile(segments, color)
            return
        self._fill_profile(segments, shade(color, SHADOW))
        self._fill_profile(segments, color, scale=1 - LIT_SHIFT, light=LIT_SHIFT)
        self._fill_profile(segments, mix(color, (255, 255, 255), HIGHLIGHT_MIX),
                           scale=0.32, light=0.5)

    def line(self, a: Point, b: Point, width: float, color: Color) -> None:
        """Plain stroke with round ends (details, creases, lashes)."""
        self._capsule_px(a, b, width / 2, width / 2, color)

    def polygon(self, points: Sequence[Point], color: Color, outline: bool = True) -> None:
        if outline:
            self.stroke_poly(points)
        pygame.draw.polygon(self.canvas, color, [self.p(q) for q in points])

    def poly_shaded(self, points: Sequence[Point], color: Color, outline: bool = True,
                    depth: float = 0.8) -> None:
        """Polygon with a hard shadow band on the side away from the light."""
        if outline:
            self.stroke_poly(points)
        pygame.draw.polygon(self.canvas, shade(color, SHADOW), [self.p(q) for q in points])
        cx = sum(q[0] for q in points) / len(points)
        cy = sum(q[1] for q in points) / len(points)
        # The lit tone is the shape shrunk around its centre and moved towards the
        # light; the move is limited by the shape's thickness (``inner``), so the
        # tone always stays inside - also for long thin bands like belts.
        inner = _inner_radius(points, (cx, cy))
        extent = max(math.hypot(q[0] - cx, q[1] - cy) for q in points)
        move = min(inner, extent * 0.6) * (1 - depth) * 1.6
        lx, ly = self.light[0] * move, self.light[1] * move
        lit = [(cx + (q[0] - cx) * depth + lx, cy + (q[1] - cy) * depth + ly) for q in points]
        pygame.draw.polygon(self.canvas, color, [self.p(q) for q in lit])
        # highlight: shrunk around the centre and nudged towards the light
        hx, hy = cx + self.light[0] * inner * 0.45, cy + self.light[1] * inner * 0.45
        top = [(hx + (q[0] - cx) * 0.42, hy + (q[1] - cy) * 0.42) for q in points]
        pygame.draw.polygon(self.canvas, mix(color, (255, 255, 255), HIGHLIGHT_MIX),
                            [self.p(q) for q in top])

    def ellipse(self, c: Point, rx: float, ry: float, color: Color, angle: float = 0.0,
                outline: bool = False) -> None:
        """(Rotated) ellipse; ``angle`` in degrees."""
        self.polygon(ellipse_points(c, rx, ry, angle), color, outline)


def ellipse_points(c: Point, rx: float, ry: float, angle: float = 0.0,
                   steps: int = 20) -> list[Point]:
    """Polygon approximating a rotated ellipse."""
    rad = math.radians(angle)
    cos_a, sin_a = math.cos(rad), math.sin(rad)
    points = []
    for i in range(steps):
        t = 2 * math.pi * i / steps
        x, y = math.cos(t) * rx, math.sin(t) * ry
        points.append((c[0] + x * cos_a - y * sin_a, c[1] + x * sin_a + y * cos_a))
    return points


def _inner_radius(points: Sequence[Point], c: Point) -> float:
    """Distance from ``c`` to the nearest edge of the polygon (its thickness)."""
    best = math.inf
    n = len(points)
    for i in range(n):
        (ax, ay), (bx, by) = points[i], points[(i + 1) % n]
        ex, ey = bx - ax, by - ay
        length2 = ex * ex + ey * ey
        t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((c[0] - ax) * ex + (c[1] - ay) * ey)
                                                  / length2))
        best = min(best, math.hypot(c[0] - ax - ex * t, c[1] - ay - ey * t))
    return best


def mix(a: Color, b: Color, t: float) -> Color:
    """Blend two colours (0 = a, 1 = b)."""
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t),
            round(a[2] + (b[2] - a[2]) * t))
