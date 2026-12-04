"""The ten arenas (maps): colours, landmarks and weather of every stage.

An :class:`Arena` only *describes* a stage. :func:`draw_scenery` paints its
static background (sky, landmarks, floor); the animated parts (particles,
lantern flicker) are handled by :class:`src.game.graphics.stage.Stage`.
All coordinates are logical (960x540), the floor line is ``GROUND``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass

import pygame

from src.game import gfx, settings
from src.game.graphics.effects import glow

Color = tuple[int, int, int]
W, H = settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT
GROUND = settings.GROUND_Y


@dataclass(frozen=True)
class Arena:
    """Description of one stage.

    Attributes:
        name / subtitle: German texts for the map selection.
        sky: Gradient colours (top, middle, horizon).
        sun: Colour of the moon/sun disc (``None`` = none).
        sun_pos / sun_r: Position and radius of the disc.
        stars: Number of stars in the sky.
        hills: Far and near mountain colours.
        landmarks: Names of the painters in :data:`LANDMARKS`, back to front.
        wall: Colours of the courtyard wall (``None`` = open view).
        floor: Floor gradient (top, bottom) and joint colour.
        floor_style: ``tiles`` | ``planks`` | ``plain``.
        lights: Positions of stone lanterns (their glow flickers).
        light_color: Colour of the lantern glow.
        particles: ``petals`` | ``leaves`` | ``snow`` | ``embers`` | ``rain`` |
            ``dust`` | ``fireflies`` | ``maple`` | ``none``.
        particle_colors: Two colours the particles alternate between.
    """

    name: str
    subtitle: str
    sky: tuple[Color, Color, Color]
    sun: Color | None
    hills: tuple[Color, Color]
    floor: tuple[Color, Color, Color]
    landmarks: tuple[str, ...] = ()
    sun_pos: tuple[int, int] = (730, 128)
    sun_r: int = 52
    stars: int = 0
    wall: tuple[Color, Color] | None = None
    floor_style: str = "tiles"
    lights: tuple[tuple[int, int], ...] = ()
    light_color: Color = (255, 170, 80)
    particles: str = "none"
    particle_colors: tuple[Color, Color] = ((250, 190, 215), (215, 130, 170))


def _lerp(a: Color, b: Color, t: float) -> Color:
    t = max(0.0, min(1.0, t))
    return (int(a[0] + (b[0] - a[0]) * t), int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


def _shade(c: Color, k: float) -> Color:
    return _lerp(c, (0, 0, 0), 1 - k) if k < 1 else _lerp(c, (255, 255, 255), k - 1)


# =============================================================================
# Landmarks (each draws onto the scenery surface in logical coordinates)
# =============================================================================
def _mountains(surf: pygame.Surface, color: Color, base: int, height: int, seed: int,
               roughness: int, peaks: bool = False) -> None:
    rng = random.Random(seed)
    points: list[tuple[float, float]] = [(0, H)]
    x = 0
    y = base - rng.randint(0, height)
    while x <= W + 60:
        points.append((x, y))
        x += rng.randint(40, roughness)
        y = max(base - height, min(base - 10, y + rng.randint(-height // 2, height // 2)))
    points.append((W, H))
    gfx.polygon(surf, color, points)
    if peaks:   # snow caps on the highest points
        for i in range(1, len(points) - 2):
            px, py = points[i]
            if py < base - height * 0.55 and points[i - 1][1] > py < points[i + 1][1]:
                gfx.polygon(surf, (236, 242, 250), [(px - 22, py + 18), (px, py),
                                                    (px + 22, py + 18), (px + 6, py + 12),
                                                    (px - 6, py + 15)])


def _pagoda(surf: pygame.Surface, color: Color = (18, 12, 28), cx: int = 120,
            base: int = GROUND - 40, scale: float = 1.1) -> None:
    body_w, level_h = int(46 * scale), int(34 * scale)
    y = base
    for level in range(3):
        w = body_w - level * int(10 * scale)
        gfx.rect(surf, color, (cx - w // 2, y - level_h, w, level_h))
        roof_w = w + int(46 * scale)
        roof_y = y - level_h
        gfx.polygon(surf, color, [
            (cx - roof_w // 2 - 8, roof_y + 2), (cx - roof_w // 2, roof_y - 8),
            (cx + roof_w // 2, roof_y - 8), (cx + roof_w // 2 + 8, roof_y + 2),
            (cx + w // 2, roof_y - 14), (cx - w // 2, roof_y - 14),
        ])
        y = roof_y - 14
    gfx.line(surf, color, (cx, y), (cx, y - int(30 * scale)), 3)


def _torii(surf: pygame.Surface, cx: int = int(W * 0.6), base: int = GROUND - 18,
           scale: float = 0.9, color: Color = (90, 28, 36)) -> None:
    span, pillar_h = int(150 * scale), int(150 * scale)
    pw = max(4, int(10 * scale))
    for side in (-1, 1):
        x = cx + side * span // 2
        gfx.rect(surf, color, (x - pw // 2, base - pillar_h, pw, pillar_h))
    beam_y = base - pillar_h
    gfx.polygon(surf, color, [
        (cx - span // 2 - 34, beam_y - 6), (cx + span // 2 + 34, beam_y - 6),
        (cx + span // 2 + 24, beam_y - 20), (cx - span // 2 - 24, beam_y - 20),
    ])
    gfx.rect(surf, color, (cx - span // 2 - 10, beam_y + 18, span + 20, 8))
    gfx.rect(surf, color, (cx - 4, beam_y - 6, 8, 26))


def lantern(surf: pygame.Surface, x: int, y: int, stone: Color = (60, 54, 66)) -> None:
    """Stone lantern (tōrō) standing on the floor; its window is at ``(x, y + 11)``."""
    dark = _shade(stone, 0.6)
    gfx.rect(surf, dark, (x - 6, y + 30, 12, GROUND - y - 30))
    gfx.rect(surf, stone, (x - 16, y + 20, 32, 10))
    gfx.rect(surf, stone, (x - 12, y, 24, 22))
    gfx.rect(surf, (255, 200, 120), (x - 6, y + 5, 12, 12))
    gfx.polygon(surf, stone, [(x - 22, y), (x + 22, y), (x + 10, y - 12), (x - 10, y - 12)])
    gfx.circle(surf, stone, (x, y - 14), 4)


def _temple(surf: pygame.Surface, arena: Arena) -> None:
    _pagoda(surf)
    _torii(surf)


def _bamboo(surf: pygame.Surface, arena: Arena) -> None:
    rng = random.Random(5)
    for layer, (color, count, width) in enumerate((((54, 92, 60), 26, 7),
                                                   ((36, 70, 44), 16, 10))):
        for _ in range(count):
            x = rng.randint(-10, W + 10)
            w = width + rng.randint(-2, 2)
            lean = rng.uniform(-14, 14)
            top = rng.randint(-40, 60)
            base = GROUND - 30 if layer == 0 else GROUND
            gfx.polygon(surf, color, [(x, base), (x + w, base), (x + w + lean, top),
                                      (x + lean, top)])
            for k in range(1, 8):          # nodes
                t = k / 8
                ny = base + (top - base) * t
                nx = x + lean * t
                gfx.line(surf, _shade(color, 1.25), (nx - 1, ny), (nx + w + 1, ny), 2)
                if rng.random() < 0.35:    # leaves
                    side = rng.choice((-1, 1))
                    tip = (nx + w / 2 + side * 26, ny - 10)
                    gfx.polygon(surf, _shade(color, 1.15), [(nx + w / 2, ny), tip,
                                                           (nx + w / 2 + side * 8, ny + 4)])


def _snow_pines(surf: pygame.Surface, arena: Arena) -> None:
    rng = random.Random(8)
    for i in range(14):
        x = i * 74 + rng.randint(-20, 20)
        h = rng.randint(90, 160)
        base = GROUND - 26 + rng.randint(-6, 6)
        dark = (30, 52, 62)
        gfx.rect(surf, (52, 40, 40), (x - 4, base - 16, 8, 16))
        for k in range(4):
            w = 40 - k * 8
            y0 = base - 12 - k * h / 5
            tri = [(x - w, y0), (x + w, y0), (x, y0 - h / 3)]
            gfx.polygon(surf, dark, tri)
            gfx.polygon(surf, (232, 240, 250), [(x - w * 0.45, y0 - h / 6), (x, y0 - h / 3),
                                                (x + w * 0.45, y0 - h / 6),
                                                (x, y0 - h / 5)])
    gfx.rect(surf, (220, 230, 244), (0, GROUND - 28, W, 28))


def _volcano(surf: pygame.Surface, arena: Arena) -> None:
    cx, top = 600, 150
    glow(surf, (cx, top), 160, (255, 90, 30), 120)
    gfx.polygon(surf, (40, 18, 20), [(cx - 380, GROUND - 30), (cx - 60, top),
                                     (cx + 60, top), (cx + 400, GROUND - 30)])
    gfx.ellipse(surf, (255, 150, 50), (cx - 60, top - 8, 120, 18))
    for dx, length in ((-30, 160), (20, 220), (45, 120)):   # lava streams
        pts = [(cx + dx + math.sin(k * 0.7) * 8 + k * dx * 0.08, top + k * length / 10)
               for k in range(11)]
        gfx.lines(surf, (255, 110, 30), False, pts, 4)
    gfx.rect(surf, (52, 22, 20), (0, GROUND - 30, W, 30))
    for x in range(0, W, 70):   # glowing cracks in the rock wall
        gfx.line(surf, (230, 90, 30), (x, GROUND - 26), (x + 18, GROUND - 6), 2)


def _harbor(surf: pygame.Surface, arena: Arena) -> None:
    sea_top = GROUND - 110
    for y in range(sea_top, GROUND):
        t = (y - sea_top) / (GROUND - sea_top)
        gfx.rect(surf, _lerp((210, 120, 110), (60, 40, 80), t), (0, y, W, 1))
    sx = arena.sun_pos[0]
    for k in range(9):   # sun reflection on the water
        w = 90 - k * 8
        gfx.rect(surf, (255, 200, 120), (sx - w / 2, sea_top + 6 + k * 11, w, 3))
    for bx, size in ((180, 1.0), (330, 0.6), (820, 0.8)):   # sailing boats
        by = sea_top + 30 * size + 10
        gfx.polygon(surf, (40, 24, 50), [(bx - 40 * size, by), (bx + 40 * size, by),
                                         (bx + 28 * size, by + 12 * size),
                                         (bx - 28 * size, by + 12 * size)])
        gfx.polygon(surf, (40, 24, 50), [(bx, by - 70 * size), (bx, by - 4),
                                         (bx + 34 * size, by - 4)])
    gfx.rect(surf, (60, 40, 48), (0, GROUND - 26, W, 26))
    for x in range(10, W, 60):   # pier posts
        gfx.rect(surf, (44, 28, 36), (x, GROUND - 40, 10, 40))


def _city(surf: pygame.Surface, arena: Arena) -> None:
    rng = random.Random(21)
    for layer, (color, min_h, max_h) in enumerate((((32, 22, 58), 120, 260),
                                                   ((18, 12, 34), 80, 200))):
        x = -10
        while x < W:
            w = rng.randint(40, 90)
            h = rng.randint(min_h, max_h)
            top = GROUND - 20 - h
            gfx.rect(surf, color, (x, top, w, h + 20))
            for wy in range(top + 10, GROUND - 30, 14):
                for wx in range(x + 6, x + w - 8, 12):
                    if rng.random() < 0.38:
                        lit = rng.choice(((255, 220, 140), (140, 220, 255), (255, 120, 200)))
                        gfx.rect(surf, _shade(lit, 0.6 + 0.4 * layer), (wx, wy, 6, 7))
            if layer == 1 and rng.random() < 0.45:   # neon sign
                neon = rng.choice(((255, 60, 170), (60, 230, 255), (255, 200, 60)))
                sign = (x + 8, top + 18, 12, rng.randint(40, 70))
                glow(surf, (sign[0] + 6, sign[1] + sign[3] / 2), 40, neon, 90)
                gfx.rect(surf, neon, sign, border_radius=3)
            x += w + rng.randint(2, 14)


def _ruins(surf: pygame.Surface, arena: Arena) -> None:
    stone, dark = (196, 160, 112), (150, 116, 80)
    for x, h, broken in ((90, 210, False), (200, 150, True), (690, 230, False),
                         (800, 120, True), (880, 190, False)):
        gfx.rect(surf, stone, (x - 18, GROUND - 30 - h, 36, h))
        for k in range(1, 4):
            gfx.line(surf, dark, (x - 8 + k * 5, GROUND - 30 - h), (x - 8 + k * 5, GROUND - 30),
                     2)
        if broken:
            gfx.polygon(surf, arena.sky[2], [(x - 19, GROUND - 30 - h), (x + 19, GROUND - 30 - h),
                                             (x + 19, GROUND - 30 - h + 22),
                                             (x - 4, GROUND - 30 - h + 8)])
        else:
            gfx.rect(surf, dark, (x - 26, GROUND - 42 - h, 52, 14))
    gfx.rect(surf, dark, (664, GROUND - 270, 252, 18))   # lintel between pillars
    gfx.polygon(surf, (214, 176, 120), [(0, GROUND - 20), (180, GROUND - 46), (420, GROUND - 24),
                                        (640, GROUND - 40), (W, GROUND - 22), (W, GROUND),
                                        (0, GROUND)])


def _lake(surf: pygame.Surface, arena: Arena) -> None:
    lake_top = GROUND - 120
    for y in range(lake_top, GROUND):
        t = (y - lake_top) / (GROUND - lake_top)
        gfx.rect(surf, _lerp((30, 70, 84), (10, 28, 40), t), (0, y, W, 1))
    sx = arena.sun_pos[0]
    for k in range(10):   # moon reflection
        w = 60 - k * 4 + (k % 3) * 6
        gfx.rect(surf, (200, 226, 220), (sx - w / 2, lake_top + 6 + k * 11, w, 2))
    rng = random.Random(4)
    for _ in range(16):   # lotus pads and flowers
        x, y = rng.randint(0, W), rng.randint(lake_top + 20, GROUND - 14)
        gfx.ellipse(surf, (40, 110, 80), (x - 16, y - 4, 32, 9))
        if rng.random() < 0.5:
            gfx.polygon(surf, (250, 170, 200), [(x - 6, y - 2), (x, y - 12), (x + 6, y - 2)])
    for x in list(range(0, 140, 9)) + list(range(820, W, 9)):   # reeds
        h = rng.randint(40, 90)
        gfx.line(surf, (24, 50, 40), (x, GROUND), (x + rng.randint(-6, 6), GROUND - h), 2)


def _maples(surf: pygame.Surface, arena: Arena) -> None:
    _pagoda(surf, color=(56, 26, 30), cx=480, base=GROUND - 34, scale=0.95)
    rng = random.Random(12)
    for x in (70, 240, 700, 880):
        trunk = (60, 34, 30)
        gfx.polygon(surf, trunk, [(x - 8, GROUND - 30), (x + 8, GROUND - 30),
                                  (x + 4, GROUND - 170), (x - 4, GROUND - 170)])
        for _ in range(14):
            cx = x + rng.randint(-80, 80)
            cy = GROUND - 190 + rng.randint(-60, 50)
            r = rng.randint(26, 46)
            color = rng.choice(((214, 72, 40), (236, 118, 44), (190, 46, 40), (245, 160, 60)))
            gfx.circle(surf, color, (cx, cy), r)
    _torii(surf, cx=480, base=GROUND - 18, scale=0.75, color=(170, 36, 36))


def _clouds(surf: pygame.Surface, arena: Arena) -> None:
    rng = random.Random(9)
    for layer, color in enumerate(((236, 242, 252), (255, 255, 255))):
        for _ in range(26):
            x = rng.randint(-40, W + 40)
            y = GROUND - 90 + layer * 40 + rng.randint(-30, 30)
            r = rng.randint(28, 60)
            gfx.circle(surf, _shade(color, 0.93), (x, y + 6), r)
            gfx.circle(surf, color, (x, y), r)
    # castle (tenshu) on a cloud
    cx, base = 220, GROUND - 120
    white, roof = (246, 244, 238), (52, 72, 96)
    for level, (w, h) in enumerate(((120, 40), (92, 34), (64, 30))):
        y = base - sum(hh + 14 for _, hh in ((120, 40), (92, 34), (64, 30))[:level])
        gfx.rect(surf, white, (cx - w / 2, y - h, w, h))
        for wx in range(int(cx - w / 2 + 10), int(cx + w / 2 - 10), 16):
            gfx.rect(surf, (90, 90, 100), (wx, y - h + 10, 6, 10))
        gfx.polygon(surf, roof, [(cx - w / 2 - 22, y - h), (cx + w / 2 + 22, y - h),
                                 (cx + w / 2 - 4, y - h - 14), (cx - w / 2 + 4, y - h - 14)])
    gfx.rect(surf, (236, 242, 252), (0, GROUND - 30, W, 30))


LANDMARKS: dict[str, Callable[[pygame.Surface, Arena], None]] = {
    "temple": _temple, "bamboo": _bamboo, "snow_pines": _snow_pines, "volcano": _volcano,
    "harbor": _harbor, "city": _city, "ruins": _ruins, "lake": _lake, "maples": _maples,
    "clouds": _clouds,
}


# =============================================================================
# Scenery
# =============================================================================
def draw_scenery(arena: Arena) -> pygame.Surface:
    """Paint the static background of ``arena`` at the current ``gfx.SCALE``."""
    surf = gfx.surface((W, H))
    top, mid, low = arena.sky
    for y in range(GROUND):
        t = y / GROUND
        color = _lerp(top, mid, t / 0.6) if t < 0.6 else _lerp(mid, low, (t - 0.6) / 0.4)
        gfx.rect(surf, color, (0, y, W, 1))

    rng = random.Random(7)
    for _ in range(arena.stars):
        x, y = rng.randint(0, W), rng.randint(0, int(GROUND * 0.55))
        b = rng.randint(140, 255)
        gfx.circle(surf, (b, b, min(255, b + 20)), (x, y), 1.4 if rng.random() < 0.12 else 0.75)

    if arena.sun is not None:
        glow(surf, arena.sun_pos, arena.sun_r * 2.3, _shade(arena.sun, 0.7), 120)
        gfx.circle(surf, arena.sun, arena.sun_pos, arena.sun_r)
        if arena.stars:   # a moon gets craters
            cx, cy = arena.sun_pos
            for dx, dy, r in ((-14, -10, 9), (16, 12, 6), (4, 22, 5), (-20, 18, 4)):
                gfx.circle(surf, _shade(arena.sun, 0.92), (cx + dx, cy + dy), r * arena.sun_r / 52)

    far, near = arena.hills
    snowy = "snow_pines" in arena.landmarks
    _mountains(surf, far, GROUND - 120, 110, seed=3, roughness=110, peaks=snowy)
    _mountains(surf, near, GROUND - 60, 70, seed=11, roughness=80)
    for name in arena.landmarks:
        LANDMARKS[name](surf, arena)

    if arena.wall is not None:
        wall, cap = arena.wall
        gfx.rect(surf, wall, (0, GROUND - 40, W, 40))
        gfx.rect(surf, cap, (0, GROUND - 44, W, 6))
        for x in range(0, W, 48):
            gfx.line(surf, _shade(wall, 0.85), (x, GROUND - 38), (x, GROUND), 2)
    stone = arena.wall[1] if arena.wall else (60, 54, 66)
    for x, y in arena.lights:
        lantern(surf, x, y, stone)
    _floor(surf, arena)
    return surf


def _floor(surf: pygame.Surface, arena: Arena) -> None:
    floor_top, floor_bottom, joint = arena.floor
    for y in range(GROUND, H):
        t = (y - GROUND) / (H - GROUND)
        gfx.rect(surf, _lerp(floor_top, floor_bottom, t), (0, y, W, 1))
    gfx.line(surf, _shade(floor_top, 1.35), (0, GROUND), (W, GROUND), 2)
    if arena.floor_style == "plain":
        return
    vanishing = (W // 2, GROUND - 260)
    t_top = (GROUND - vanishing[1]) / (H - vanishing[1])
    if arena.floor_style == "tiles":
        for i in range(-14, 15):
            x_bottom = W // 2 + i * 90
            x_top = vanishing[0] + (x_bottom - vanishing[0]) * t_top
            gfx.line(surf, joint, (x_top, GROUND + 2), (x_bottom, H), 1)
    for k in range(1, 5 if arena.floor_style == "tiles" else 8):
        steps = 5 if arena.floor_style == "tiles" else 8
        y = GROUND + int((H - GROUND) * (k / steps) ** 1.5)
        gfx.line(surf, joint, (0, y), (W, y), 1)


def build_scenery(arena: Arena) -> pygame.Surface:
    """Static background at screen resolution (supersampled for smooth edges)."""
    target = gfx.px(W), gfx.px(H)
    with gfx.render_scale(gfx.SCALE * 2):
        surf = draw_scenery(arena)
    return pygame.transform.smoothscale(surf, target)


_previews: dict[tuple[str, int, int, float], pygame.Surface] = {}


def preview(arena: Arena, size: tuple[int, int]) -> pygame.Surface:
    """Small picture of an arena for the map selection (pixel surface, cached)."""
    key = (arena.name, size[0], size[1], gfx.SCALE)
    image = _previews.get(key)
    if image is None:
        pixels = (gfx.px(size[0]), gfx.px(size[1]))
        with gfx.render_scale(pixels[0] / W * 2):
            big = draw_scenery(arena)
        image = pygame.transform.smoothscale(big, pixels)
        _previews[key] = image
    return image


# =============================================================================
# The ten arenas
# =============================================================================
ARENAS: list[Arena] = [
    Arena("Tempelhof", "Mondnacht unter Kirschblüten",
          sky=((12, 10, 30), (46, 26, 66), (122, 58, 88)), sun=(246, 236, 214), stars=110,
          hills=((52, 36, 78), (32, 22, 50)), landmarks=("temple",),
          wall=((40, 30, 48), (58, 44, 66)),
          floor=((70, 56, 74), (30, 24, 36), (52, 42, 58)),
          lights=((70, 360), (250, 384), (710, 384), (890, 360)), particles="petals"),
    Arena("Bambushain", "Goldene Abendstunde",
          sky=((44, 64, 70), (150, 150, 100), (240, 200, 120)), sun=(255, 226, 150),
          sun_pos=(260, 200), sun_r=44, hills=((90, 110, 80), (60, 84, 60)),
          landmarks=("bamboo",), floor=((120, 96, 64), (70, 54, 40), (92, 72, 50)),
          floor_style="planks", lights=((150, 384), (810, 384)), particles="leaves",
          particle_colors=((140, 190, 90), (90, 140, 70))),
    Arena("Schneegipfel", "Eisiger Bergpass",
          sky=((70, 96, 150), (150, 176, 214), (224, 230, 242)), sun=(255, 252, 240),
          sun_pos=(780, 110), sun_r=36, hills=((160, 176, 206), (120, 140, 176)),
          landmarks=("snow_pines",), floor=((236, 242, 250), (190, 204, 226), (200, 212, 232)),
          floor_style="plain", particles="snow",
          particle_colors=((255, 255, 255), (220, 232, 250))),
    Arena("Vulkanschmiede", "Glühende Lavafelder",
          sky=((26, 8, 12), (96, 26, 24), (210, 80, 40)), sun=None,
          hills=((70, 24, 24), (44, 16, 18)), landmarks=("volcano",),
          floor=((62, 30, 28), (24, 12, 14), (180, 70, 30)), lights=((90, 384), (870, 384)),
          light_color=(255, 110, 40), particles="embers",
          particle_colors=((255, 170, 60), (255, 90, 30))),
    Arena("Sonnenhafen", "Sonnenuntergang am Meer",
          sky=((60, 40, 96), (220, 110, 100), (255, 190, 120)), sun=(255, 200, 110),
          sun_pos=(600, 330), sun_r=60, hills=((140, 80, 110), (100, 60, 96)),
          landmarks=("harbor",), floor=((132, 92, 72), (70, 46, 42), (96, 66, 54)),
          floor_style="planks", particles="none"),
    Arena("Neonstadt", "Regennacht in der Großstadt",
          sky=((8, 6, 22), (30, 20, 62), (90, 44, 120)), sun=None,
          hills=((24, 18, 46), (16, 12, 32)), landmarks=("city",),
          floor=((44, 36, 64), (14, 12, 22), (120, 60, 160)), particles="rain",
          lights=((80, 384), (880, 384)), light_color=(255, 80, 200),
          particle_colors=((160, 180, 230), (120, 140, 200))),
    Arena("Wüstenruine", "Vergessener Tempel im Sand",
          sky=((80, 140, 210), (190, 196, 190), (244, 206, 150)), sun=(255, 250, 210),
          sun_pos=(820, 90), sun_r=40, hills=((220, 176, 120), (204, 156, 100)),
          landmarks=("ruins",), floor=((226, 186, 128), (176, 130, 84), (200, 156, 104)),
          floor_style="plain", particles="dust",
          particle_colors=((240, 214, 170), (210, 180, 130))),
    Arena("Lotussee", "Glühwürmchen über dem Wasser",
          sky=((6, 18, 30), (18, 48, 66), (46, 92, 100)), sun=(220, 240, 230), stars=90,
          sun_pos=(520, 110), sun_r=40, hills=((22, 52, 60), (14, 36, 44)),
          landmarks=("lake",), floor=((96, 70, 54), (46, 32, 28), (70, 50, 40)),
          floor_style="planks", lights=((60, 384), (900, 384)), light_color=(200, 255, 170),
          particles="fireflies", particle_colors=((220, 255, 140), (180, 240, 120))),
    Arena("Herbstschrein", "Ahornblätter im Wind",
          sky=((70, 40, 70), (196, 100, 76), (250, 182, 112)), sun=(255, 220, 150),
          sun_pos=(150, 120), sun_r=46, hills=((150, 80, 70), (110, 56, 54)),
          landmarks=("maples",), wall=((96, 54, 48), (130, 72, 60)),
          floor=((150, 110, 86), (84, 58, 48), (120, 86, 66)),
          lights=((380, 384), (580, 384)), particles="maple",
          particle_colors=((230, 90, 40), (250, 160, 60))),
    Arena("Wolkenburg", "Hoch über den Wolken",
          sky=((50, 110, 196), (120, 176, 232), (214, 234, 250)), sun=(255, 252, 220),
          sun_pos=(760, 100), sun_r=42, hills=((176, 204, 236), (150, 184, 226)),
          landmarks=("clouds",), floor=((206, 200, 192), (150, 142, 134), (176, 168, 160)),
          particles="petals", particle_colors=((255, 255, 255), (230, 220, 240))),
]
