"""Special attack effects, projectiles and hit sparks (screen coordinates)."""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import pygame

from src.game import gfx, settings
from src.game.graphics.looks import Color, look_for, shade

if TYPE_CHECKING:
    from src.game.projectile import Projectile

Point = tuple[float, float]
_rng = random.Random()


_glow_cache: dict[tuple[int, Color, int], pygame.Surface] = {}


def _glow_surface(r: int, color: Color, alpha: int) -> pygame.Surface:
    """Radial gradient (black edge -> colour centre) of pixel radius ``r``."""
    key = (r, color, alpha)
    layer = _glow_cache.get(key)
    if layer is None:
        layer = pygame.Surface((r * 2, r * 2))
        layer.fill((0, 0, 0))
        rings = max(4, min(32, r // 3))
        for i in range(rings):
            t = 1 - i / rings                     # 1 = outer ring
            k = min(1.0, alpha / 255 * 1.8 * (1 - t) ** 1.4)  # smooth falloff
            pygame.draw.circle(layer, tuple(int(c * k) for c in color), (r, r),
                               max(1, int(r * t)))
        if len(_glow_cache) > 512:
            _glow_cache.clear()
        _glow_cache[key] = layer
    return layer


def glow(surface: pygame.Surface, center: Point, radius: float, color: Color,
         alpha: int = 90) -> None:
    """Soft additive glow (radial gradient added to the colours below)."""
    r = max(2, gfx.px(radius))
    alpha = max(0, min(255, int(alpha) // 8 * 8))  # quantised for the cache
    layer = _glow_surface(r, color, alpha)
    cx, cy = gfx.pt(center)
    surface.blit(layer, (round(cx) - r, round(cy) - r), special_flags=pygame.BLEND_RGB_ADD)


# --- special attacks -----------------------------------------------------------------
def draw_lightning(surface: pygame.Surface, area: pygame.Rect, color: Color) -> None:
    """Jagged bolts striking down into ``area`` (Raiko's thunder hammer)."""
    for _ in range(3):
        x = _rng.uniform(area.left, area.right)
        y = float(area.top - 140)
        points = [(x, y)]
        while y < settings.GROUND_Y:
            y += _rng.uniform(18, 34)
            x += _rng.uniform(-16, 16)
            points.append((x, min(y, settings.GROUND_Y)))
        gfx.lines(surface, shade(color, 0.7), False, points, 7)
        gfx.lines(surface, color, False, points, 4)
        gfx.lines(surface, (255, 255, 255), False, points, 1)
    glow(surface, (area.centerx, settings.GROUND_Y - 6), 70, color, 70)


def draw_serpent(surface: pygame.Surface, start: Point, end: Point, color: Color,
                 time: float, progress: float) -> None:
    """A snake shooting from the hand to ``end`` (Mamushi's viper fang)."""
    sx, sy = start
    ex = sx + (end[0] - sx) * progress
    ey = sy + (end[1] - sy) * progress
    length = math.hypot(ex - sx, ey - sy)
    if length < 4:
        return
    dx, dy = (ex - sx) / length, (ey - sy) / length
    px, py = -dy, dx
    steps = max(4, int(length / 8))
    points = []
    for i in range(steps + 1):
        t = i / steps
        wave = math.sin(t * math.pi * 3 - time * 18) * 7 * (1 - t * 0.6)
        points.append((sx + dx * length * t + px * wave, sy + dy * length * t + py * wave))
    dark = shade(color, 0.45)
    for i in range(len(points) - 1):
        width = int(12 - 6 * i / len(points))
        gfx.line(surface, dark, points[i], points[i + 1], width + 4)
    for i in range(len(points) - 1):
        width = int(12 - 6 * i / len(points))
        gfx.line(surface, color, points[i], points[i + 1], width)
    # Belly pattern
    for i in range(1, len(points) - 1, 2):
        gfx.circle(surface, shade(color, 1.35), points[i], 2)
    head = points[-1]
    direction = 1 if dx >= 0 else -1
    gfx.ellipse(surface, dark, (head[0] - 11, head[1] - 8, 22, 16))
    gfx.ellipse(surface, color, (head[0] - 9, head[1] - 6, 18, 12))
    eye = (head[0] + direction * 3, head[1] - 2)
    gfx.circle(surface, (250, 220, 40), eye, 3)
    gfx.circle(surface, (10, 10, 10), eye, 1)
    tongue = (head[0] + direction * 18, head[1] + 1)
    gfx.line(surface, (220, 40, 60), (head[0] + direction * 9, head[1] + 1), tongue, 2)
    gfx.line(surface, (220, 40, 60), tongue, (tongue[0] + direction * 4, tongue[1] - 3), 2)
    gfx.line(surface, (220, 40, 60), tongue, (tongue[0] + direction * 4, tongue[1] + 3), 2)


def draw_trail(surface: pygame.Surface, points: list[Point], color: Color,
               width: int = 12) -> None:
    """Fading arc following a moving limb (Hana's crescent kick)."""
    if len(points) < 2:
        return
    pad = width
    left = min(p[0] for p in points) - pad
    top = min(p[1] for p in points) - pad
    right = max(p[0] for p in points) + pad
    bottom = max(p[1] for p in points) + pad
    layer = gfx.surface((right - left, bottom - top), alpha=True)
    local = [(x - left, y - top) for x, y in points]
    n = len(local)
    for i in range(n - 1):
        alpha = int(220 * (i + 1) / n)
        w = max(2, int(width * (i + 1) / n))
        gfx.line(layer, (*color, alpha), local[i], local[i + 1], w)
        gfx.circle(layer, (*color, alpha), local[i + 1], w / 2)
    gfx.blit(surface, layer, (left, top))


def draw_speed_lines(surface: pygame.Surface, center: Point, facing: int,
                     color: Color) -> None:
    """Horizontal streaks behind a dashing fighter."""
    for _ in range(5):
        y = center[1] + _rng.uniform(-45, 35)
        x = center[0] - facing * _rng.uniform(30, 60)
        length = _rng.uniform(30, 70)
        gfx.line(surface, color, (x, y), (x - facing * length, y), 2)


def draw_whirl(surface: pygame.Surface, center: Point, radius: float, color: Color,
               time: float) -> None:
    """Spinning wind arcs around a point (wind kick)."""
    for i in range(3):
        r = radius * (0.65 + 0.18 * i)
        start = time * (9 + i * 2) + i * 2.1
        box = (center[0] - r, center[1] - r * 0.55, r * 2, r * 1.1)
        gfx.arc(surface, shade(color, 1.0 - i * 0.12), box, start, start + 2.0, 3 - i * 0.6)


def draw_slash(surface: pygame.Surface, area: pygame.Rect, facing: int, color: Color,
               fade: float) -> None:
    """Crescent-shaped sword slash filling the hitbox."""
    cx = area.left if facing > 0 else area.right
    cy = area.centery
    rx, ry = area.width, area.height * 0.9
    outer, inner = [], []
    for i in range(13):
        t = -1.2 + 2.4 * i / 12
        outer.append((cx + facing * math.cos(t) * rx, cy + math.sin(t) * ry))
        inner.append((cx + facing * math.cos(t) * rx * 0.72, cy + math.sin(t) * ry * 0.82))
    glow(surface, area.center, area.width * 0.6, color, int(70 * fade))
    crescent = outer + inner[::-1]
    gfx.polygon(surface, shade(color, 0.85 + 0.15 * fade), crescent)
    core = [(cx + (px - cx) * 0.98, cy + (py - cy) * 0.98) for px, py in outer[2:-2]]
    core += [(cx + facing * math.cos(t) * rx * 0.86, cy + math.sin(t) * ry * 0.88)
             for t in [1.2 - 2.4 * i / 12 for i in range(2, 11)]]
    gfx.polygon(surface, (255, 255, 255), core)


# --- projectiles -----------------------------------------------------------------------
def draw_projectile(surface: pygame.Surface, projectile: Projectile, time: float) -> None:
    """Draw a projectile in the style of its owner's special attack."""
    look = look_for(projectile.owner_stats)
    style = look.special_fx
    x, y, d = projectile.x, projectile.y, projectile.direction
    w, h = projectile.data.width, projectile.data.height
    color = look.fx_color

    if style == "ice":
        # Sparkling trail
        for i in range(1, 6):
            tx = x - d * i * 12
            ty = y + math.sin(time * 20 + i) * 4
            gfx.circle(surface, (*shade(color, 1.4),), (tx, ty), max(1, 5 - i))
        glow(surface, (x, y), w * 0.9, color, 70)
        tip = (x + d * w * 0.65, y)
        back = (x - d * w * 0.55, y)
        crystal = [tip, (x, y - h * 0.75), back, (x, y + h * 0.75)]
        gfx.polygon(surface, shade(color, 0.6), crystal)
        inner = [((px - x) * 0.6 + x, (py - y) * 0.6 + y) for px, py in crystal]
        gfx.polygon(surface, color, inner)
        gfx.line(surface, (255, 255, 255), back, tip, 2)
        return

    if style == "quake":
        ground = settings.GROUND_Y
        for i in range(4):  # dust behind
            dx = x - d * (12 + i * 14)
            r = 10 - i * 2 + math.sin(time * 12 + i) * 2
            gfx.circle(surface, shade(color, 0.75 + i * 0.05), (dx, ground - r * 0.6), r)
        rocks = [(-0.5, 0.7), (0.0, 1.0), (0.45, 0.6)]
        for offset, height in rocks:
            cx = x + d * offset * w
            top = ground - h * height * (1.0 + 0.1 * math.sin(time * 25 + offset * 5))
            poly = [(cx - w * 0.28, ground), (cx - w * 0.06, top), (cx + w * 0.1, top + 4),
                    (cx + w * 0.3, ground)]
            gfx.polygon(surface, (60, 44, 34), poly)
            gfx.polygon(surface, color, poly, 3)
        return

    if style == "fire":
        flicker = math.sin(time * 30)
        for i in range(1, 6):   # embers behind
            ex = x - d * i * 11
            ey = y + math.sin(time * 17 + i * 2) * 5
            gfx.circle(surface, shade(color, 1.2 - i * 0.08), (ex, ey), max(1.0, 6 - i))
        glow(surface, (x, y), w * 1.1, color, 90)
        tail = x - d * w * (1.1 + 0.1 * flicker)
        flame = [(x + d * w * 0.5, y), (x + d * w * 0.3, y - h * 0.5), (x, y - h * 0.6),
                 (tail, y - h * 0.15 * flicker), (x, y + h * 0.55),
                 (x + d * w * 0.3, y + h * 0.45)]
        gfx.polygon(surface, shade(color, 0.85), flame)
        inner = [((px - x) * 0.62 + x + d * 3, (py - y) * 0.62 + y) for px, py in flame]
        gfx.polygon(surface, (255, 220, 90), inner)
        gfx.circle(surface, (255, 252, 230), (x + d * w * 0.12, y), h * 0.2)
        return

    if style == "talisman":
        glow(surface, (x, y), w * 1.2, color, 80)
        spin = abs(math.cos(time * 7))
        pw = w * 0.8 * spin
        if pw < 7:   # seen edge-on while spinning
            gfx.line(surface, (200, 30, 40), (x, y - h / 2), (x, y + h / 2), max(2.0, pw))
            return
        paper = pygame.Rect(0, 0, 0, 0)
        paper.size = (round(pw), round(h))
        paper.center = (round(x), round(y))
        gfx.rect(surface, (250, 246, 232), paper, border_radius=2)
        gfx.rect(surface, (200, 30, 40), paper, 2, border_radius=2)
        if spin > 0.45:   # brush strokes of the seal
            for i in range(3):
                gy = paper.top + 7 + i * 8
                gfx.line(surface, (200, 30, 40), (x - pw * 0.25, gy), (x + pw * 0.25, gy + 2), 2)
        return

    # Fallback: glowing orb
    glow(surface, (x, y), w, color, 80)
    gfx.ellipse(surface, color, projectile.rect)
    gfx.ellipse(surface, (255, 255, 255), projectile.rect.inflate(-w // 2, -h // 2))


# --- hit sparks ------------------------------------------------------------------------
def draw_hit_spark(surface: pygame.Surface, pos: Point, life: int, max_life: int,
                   blocked: bool, seed: int) -> None:
    """Star burst on a clean hit, a blue shield flash on a block."""
    progress = 1 - life / max_life
    x, y = pos
    if blocked:
        radius = 14 + progress * 18
        color = (140, 200, 255)
        points = [(x + math.cos(a) * radius, y + math.sin(a) * radius)
                  for a in (math.radians(30 + 60 * i) for i in range(6))]
        gfx.polygon(surface, color, points, 3)
        glow(surface, pos, radius * 1.2, color, 60)
        return
    rng = random.Random(seed)
    glow(surface, pos, 26 + progress * 20, (255, 210, 120), 90)
    for i in range(9):
        angle = i * (2 * math.pi / 9) + rng.uniform(-0.2, 0.2)
        inner = 6 + progress * 16
        outer = inner + rng.uniform(10, 22) * (1 - progress * 0.6)
        gfx.line(surface, (255, 240, 180),
                         (x + math.cos(angle) * inner, y + math.sin(angle) * inner),
                         (x + math.cos(angle) * outer, y + math.sin(angle) * outer), 3)
    gfx.circle(surface, (255, 255, 255), pos, max(2, int(8 * (1 - progress))))
