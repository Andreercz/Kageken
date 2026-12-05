"""Heads: a realistic face (skull, jaw, eyes, nose, lips) and a hairstyle per character.

Heads are drawn in a three-quarter view looking towards ``facing``. Every
position is given in *head units* (``r`` = head radius) relative to the head
centre: ``x`` grows towards the front (the opponent), ``y`` downwards.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from src.game.graphics.looks import Color, Look, shade
from src.game.graphics.painter import Painter, Point, ellipse_points, mix

EYE_WHITE = (250, 250, 255)
HIGHLIGHT = (255, 255, 255)
BLUSH = (255, 120, 140)

# Face silhouette: egg-shaped skull + jaw polygon (defined chin and jaw angle).
SKULL = (-0.06, -0.1, 1.0)
SKULL_RX, SKULL_RY = 0.93, 1.02
JAW = ((-0.6, 0.05), (-0.5, 0.58), (-0.05, 0.92), (0.42, 1.02), (0.7, 0.94), (0.86, 0.66),
       (0.94, 0.38), (0.98, 0.02))
EYE_Y = 0.04                       # eyes sit halfway between crown and chin
# (eye width, eye height) per eye shape
EYE_SHAPES = {"round": (0.27, 0.15), "normal": (0.26, 0.12), "sharp": (0.27, 0.085)}

Spikes = Sequence[tuple[float, float]]       # (angle in degrees, length in r)
Strand = tuple[Point, Point, Point]           # two hairline points + tip


class Head:
    """Draws one head; the style methods are looked up by ``look.head_style``."""

    def __init__(self, painter: Painter, look: Look, center: Point, r: float,
                 facing: int, time: float) -> None:
        self.p = painter
        self.look = look
        self.cx, self.cy = center
        self.r = r
        self.f = facing
        self.time = time

    # --- coordinates --------------------------------------------------------------
    def q(self, x: float, y: float) -> Point:
        return self.cx + x * self.r * self.f, self.cy + y * self.r

    def qs(self, points: Sequence[Point]) -> list[Point]:
        return [self.q(x, y) for x, y in points]

    def direction(self, angle: float, dist: float) -> Point:
        """Point on a circle around the skull: 0 deg = up, positive = towards the front."""
        rad = math.radians(angle)
        sx, sy, _ = SKULL
        return self.q(sx + math.sin(rad) * dist, sy - math.cos(rad) * dist)

    # --- face -------------------------------------------------------------------------
    def face(self, skin: Color | None = None, blush: bool = False) -> None:
        skin = skin or self.look.skin
        sx, sy, _ = SKULL
        skull = ellipse_points(self.q(sx, sy), SKULL_RX * self.r, SKULL_RY * self.r, steps=28)
        jaw = self.qs(JAW)
        self.p.stroke_poly(skull)
        self.p.stroke_poly(jaw)
        self.p.poly_shaded(skull, skin, outline=False, depth=0.82)
        self.p.polygon(jaw, skin, outline=False)
        dark = shade(skin, 0.8)
        # shadow at the back of the jaw / under the ear and below the cheekbone
        self.p.polygon(self.qs([(-0.6, 0.05), (-0.5, 0.58), (-0.05, 0.92), (0.1, 0.62),
                                (-0.15, 0.2)]), dark, outline=False)
        self.p.polygon(self.qs([(0.35, 0.42), (0.62, 0.36), (0.5, 0.72), (0.32, 0.76)]),
                       mix(skin, dark, 0.55), outline=False)
        # temple / eye socket shade and the chin highlight
        self.p.ellipse(self.q(0.58, EYE_Y - 0.02), 0.26 * self.r, 0.13 * self.r,
                       mix(skin, dark, 0.45))
        self.p.ellipse(self.q(0.55, 0.9), 0.12 * self.r, 0.05 * self.r, shade(skin, 1.06))
        if blush:
            self.p.ellipse(self.q(0.62, 0.48), 0.13 * self.r, 0.05 * self.r,
                           mix(skin, BLUSH, 0.16))

    def ear(self) -> None:
        skin = self.look.skin
        self.p.ellipse(self.q(-0.22, 0.2), 0.13 * self.r, 0.21 * self.r, skin, outline=True)
        self.p.line(self.q(-0.2, 0.1), self.q(-0.24, 0.3), 0.045 * self.r, shade(skin, 0.68))

    def eyes(self, iris: Color, shape: str = "normal", brow: Color | None = None,
             angry: float = 0.0) -> None:
        """Near eye + narrower far eye, lashes and brows."""
        w, h = EYE_SHAPES[shape]
        for ex, squeeze in ((0.5, 1.0), (0.88, 0.45)):
            self._eye(ex, EYE_Y, w * squeeze, h, iris, shape)
        brow = brow or self.look.hair
        top = EYE_Y - h / 2 - 0.1
        bw = 0.075 * self.r
        self.p.limb(self.q(0.32, top - angry * 0.03), self.q(0.66, top - 0.03 + angry * 0.05),
                    bw * 1.2, bw * 0.7, brow, outline=False, shaded=False)
        self.p.limb(self.q(0.8, top - 0.02 + angry * 0.03), self.q(0.95, top + angry * 0.05),
                    bw * 0.9, bw * 0.6, brow, outline=False, shaded=False)

    def _eye(self, ex: float, ey: float, w: float, h: float, iris: Color, shape: str) -> None:
        """Almond-shaped eye; the upper lid covers the top of the iris."""
        r, p = self.r, self.p
        skin = self.look.skin
        almond = self.qs([(ex - w / 2, ey + h * 0.05), (ex - w * 0.1, ey - h / 2),
                          (ex + w * 0.3, ey - h * 0.42), (ex + w / 2, ey - h * 0.05),
                          (ex + w * 0.2, ey + h * 0.45), (ex - w * 0.2, ey + h * 0.42)])
        p.polygon(almond, mix(EYE_WHITE, skin, 0.15), outline=False)
        ir = min(h * 0.62, w * 0.3)
        ix = ex + w * 0.12
        p.circle(self.q(ix, ey + h * 0.06), ir * r, shade(iris, 0.75), outline=False)
        p.circle(self.q(ix, ey + h * 0.1), ir * 0.7 * r, iris, outline=False)
        p.circle(self.q(ix, ey + h * 0.06), ir * 0.42 * r, (14, 10, 14), outline=False)
        p.circle(self.q(ix - ir * 0.35, ey - h * 0.08), ir * 0.2 * r, HIGHLIGHT, outline=False)
        # upper lid (dark lash line + lid crease) and a soft lower lid
        lid = self.look.outline
        p.limb(almond[0], almond[1], 0.05 * r, 0.055 * r, lid, outline=False, shaded=False)
        p.limb(almond[1], almond[2], 0.055 * r, 0.05 * r, lid, outline=False, shaded=False)
        p.limb(almond[2], almond[3], 0.05 * r, 0.03 * r, lid, outline=False, shaded=False)
        crease = shade(skin, 0.7)
        p.line(self.q(ex - w * 0.3, ey - h * 0.85), self.q(ex + w * 0.32, ey - h * 0.78),
               0.025 * r, crease)
        p.line(almond[5], almond[4], 0.025 * r, shade(skin, 0.78))
        if shape == "round":      # a few lashes at the outer corner
            p.line(almond[3], self.q(ex + w / 2 + 0.05, ey - h * 0.4), 0.03 * r, lid)

    def mouth(self, kind: str = "neutral") -> None:
        skin = self.look.skin
        dark = shade(skin, 0.45)
        lip = mix(skin, (170, 70, 80), 0.3)
        r = self.r
        if kind == "grin":
            self.p.polygon(self.qs([(0.52, 0.62), (0.88, 0.58), (0.8, 0.72), (0.6, 0.72)]),
                           (90, 30, 36), outline=False)
            self.p.polygon(self.qs([(0.55, 0.625), (0.86, 0.59), (0.84, 0.64), (0.57, 0.66)]),
                           (240, 236, 226), outline=False)
            self.p.line(self.q(0.62, 0.76), self.q(0.8, 0.75), 0.04 * r, shade(lip, 0.85))
            return
        corner = 0.66 if kind == "smile" else 0.62
        # upper lip line, lower lip shape and the shadow below it
        self.p.line(self.q(0.6, corner), self.q(0.72, 0.6), 0.04 * r, dark)
        self.p.line(self.q(0.72, 0.6), self.q(0.88, 0.6), 0.04 * r, dark)
        self.p.ellipse(self.q(0.76, 0.665), 0.1 * r, 0.035 * r, lip)
        self.p.line(self.q(0.68, 0.75), self.q(0.84, 0.74), 0.03 * r, shade(skin, 0.82))

    def nose(self) -> None:
        skin = self.look.skin
        r = self.r
        # nose bridge, a tip that sticks out of the face line, the nostril
        tip = self.qs([(0.9, 0.04), (1.05, 0.36), (1.02, 0.44), (0.88, 0.46)])
        self.p.stroke_poly(tip)
        self.p.polygon(tip, skin, outline=False)
        self.p.line(self.q(0.86, 0.12), self.q(0.95, 0.38), 0.03 * r, shade(skin, 0.78))
        self.p.line(self.q(0.86, 0.44), self.q(0.93, 0.42), 0.04 * r, shade(skin, 0.55))

    # --- hair ---------------------------------------------------------------------------
    def hair(self, color: Color, spikes: Spikes, strands: Sequence[Strand] = (),
             base: float = 1.04, close: Point = (-0.1, 0.1), shine: bool = True) -> None:
        """Hair cap from spikes around the skull plus hanging bang strands."""
        tips = sorted(spikes)
        cap: list[Point] = [self.q(*close)]
        for i, (angle, length) in enumerate(tips):
            prev_angle = tips[i - 1][0] if i else angle - 14
            next_angle = tips[i + 1][0] if i + 1 < len(tips) else angle + 14
            cap.append(self.direction((prev_angle + angle) / 2, base))
            cap.append(self.direction(angle, length))
            if i + 1 == len(tips):
                cap.append(self.direction((angle + next_angle) / 2, base))
        # fringe strands stop above the eyes
        limit = EYE_Y - 0.13
        bangs = [self.qs([(x, min(y, limit)) if x > 0.2 and i == 2 else (x, y)
                          for i, (x, y) in enumerate(s)]) for s in strands]
        self.p.stroke_poly(cap)
        for strand in bangs:
            self.p.stroke_poly(strand)
        self.p.poly_shaded(cap, color, outline=False, depth=0.84)
        for strand in bangs:
            self.p.polygon(strand, color, outline=False)
            # crease line between strands
            self.p.line(strand[0], strand[2], 0.035 * self.r, shade(color, 0.62))
        if shine:  # a few lighter strands instead of a solid highlight
            light = mix(color, (255, 255, 255), 0.18)
            for angle in (-40.0, -18.0, 4.0):
                self.p.line(self.direction(angle, 0.55), self.direction(angle + 12, 0.95),
                            0.03 * self.r, light)

    def blunt_bangs(self, color: Color, depth: float = 0.05) -> None:
        """Straight-cut fringe (hime cut), ending just above the brows."""
        depth = min(depth, EYE_Y - 0.2)
        pts = self.qs([(-0.05, -0.95), (0.7, -0.75), (1.04, -0.3), (1.02, depth),
                       (0.62, depth), (0.2, depth - 0.05), (0.0, -0.3)])
        self.p.polygon(pts, color)
        for x in (0.35, 0.68):
            self.p.line(self.q(x - 0.05, -0.6), self.q(x, depth), 0.035 * self.r,
                        shade(color, 0.62))

    # ===================================================================== styles
    def draw(self) -> None:
        styles: dict[str, Callable[[], None]] = {
            "ninja": self.ninja, "monk": self.monk, "long_hair": self.long_hair,
            "helmet": self.helmet, "ponytail": self.ponytail, "hood": self.hood,
            "spiky": self.spiky, "goggles": self.goggles, "topknot": self.topknot,
            "miko": self.miko,
        }
        styles.get(self.look.head_style, self.plain)()

    def plain(self) -> None:
        self.face()
        self.ear()
        self.eyes(self.look.eye)
        self.nose()
        self.mouth()
        self.hair(self.look.hair, [(a, 1.25) for a in range(-120, 80, 30)])

    def ninja(self) -> None:
        look = self.look
        self.face()
        self.eyes(look.eye, "sharp", angry=1.0)
        # cloth mask over nose and mouth
        mask = self.qs([(-0.58, 0.3), (0.99, 0.32), (0.88, 0.45), (0.58, 0.86), (0.3, 1.02),
                        (-0.42, 0.6)])
        self.p.poly_shaded(mask, look.outfit)
        self.p.line(self.q(0.2, 0.5), self.q(0.75, 0.48), 0.04 * self.r, shade(look.outfit, 0.6))
        self.hair(look.hair, [(-150, 1.3), (-115, 1.55), (-80, 1.6), (-45, 1.55), (-10, 1.5),
                              (25, 1.38), (55, 1.2)],
                  strands=[((0.25, -0.75), (0.6, -0.62), (0.52, -0.12)),
                           ((0.55, -0.66), (0.88, -0.42), (0.95, -0.05))])
        # headband with metal plate
        band = self.qs([(-0.9, -0.42), (0.98, -0.42), (1.0, -0.22), (-0.9, -0.2)])
        self.p.poly_shaded(band, look.accent)
        self.p.polygon(self.qs([(0.45, -0.44), (0.9, -0.43), (0.92, -0.21), (0.45, -0.21)]),
                       (190, 196, 210))
        knot = self.q(-0.95, -0.32)
        for k in (0, 1):
            wave = math.sin(self.time * 9 + k) * 0.15
            tail = self.q(-1.9 - 0.3 * k, 0.05 + 0.4 * k + wave)
            self.p.limb(knot, tail, 0.22 * self.r, 0.12 * self.r, look.accent)

    def monk(self) -> None:
        look = self.look
        self.face()
        self.p.circle(self.q(-0.18, -0.48), 0.2 * self.r, shade(look.skin, 1.35), outline=False)
        self.ear()
        self.eyes(look.eye, "sharp", brow=look.hair, angry=1.0)
        # thick brows
        self.p.limb(self.q(0.22, -0.18), self.q(0.62, -0.1), 0.16 * self.r, 0.1 * self.r,
                    look.hair, outline=False, shaded=False)
        self.nose()
        beard = self.qs([(-0.2, 0.42), (0.12, 0.62), (0.6, 0.7), (0.92, 0.52), (0.78, 1.05),
                         (0.45, 1.42), (0.12, 1.18)])
        self.p.poly_shaded(beard, look.hair)
        self.p.line(self.q(0.55, 0.74), self.q(0.75, 0.72), 0.05 * self.r, (60, 20, 20))
        self.p.circle(self.q(0.55, -0.55), 0.1 * self.r, look.accent)

    def long_hair(self) -> None:
        look = self.look
        self.face(blush=True)
        self.eyes(look.eye, "round")
        self.nose()
        self.mouth("smile")
        self.hair(look.hair, [(a, 1.12) for a in range(-160, 70, 23)], close=(-0.3, 0.3))
        self.blunt_bangs(look.hair)
        # side lock in front of the ear
        self.p.limbs([(self.q(-0.3, -0.1), self.q(-0.26, 0.6), 0.22 * self.r, 0.18 * self.r),
                      (self.q(-0.26, 0.6), self.q(-0.18, 1.15), 0.18 * self.r, 0.04 * self.r)],
                     look.hair)
        # snowflake hairpin
        pin = self.q(-0.3, -0.78)
        for k in range(3):
            a = math.radians(k * 60 + self.time * 30)
            d = (math.cos(a) * 0.26 * self.r, math.sin(a) * 0.26 * self.r)
            self.p.line((pin[0] - d[0], pin[1] - d[1]), (pin[0] + d[0], pin[1] + d[1]),
                        0.09 * self.r, look.accent)
        self.p.circle(pin, 0.08 * self.r, HIGHLIGHT, outline=False)

    def helmet(self) -> None:
        look, metal = self.look, self.look.hair
        self.face()
        self.eyes(look.eye, "sharp", angry=1.2)
        # face guard (menpo) over mouth and chin
        guard = self.qs([(-0.3, 0.42), (0.99, 0.36), (0.88, 0.5), (0.6, 0.9), (0.3, 1.08),
                         (-0.35, 0.7)])
        self.p.poly_shaded(guard, shade(metal, 0.7))
        for y in (0.58, 0.74):
            self.p.line(self.q(0.15, y), self.q(0.75, y - 0.04), 0.05 * self.r,
                        shade(metal, 0.45))
        # neck guard plates (shikoro) and the dome
        for k in range(3):
            y = 0.1 + k * 0.22
            self.p.poly_shaded(self.qs([(-0.25, y - 0.2), (-1.25 - k * 0.1, y + 0.05),
                                        (-1.15 - k * 0.1, y + 0.25), (-0.2, y + 0.05)]),
                               shade(metal, 0.9 - k * 0.08))
        self.hair(metal, [(a, 1.18) for a in range(-130, 80, 26)], close=(0.1, -0.35),
                  base=1.12)
        self.p.poly_shaded(self.qs([(-0.2, -0.36), (1.12, -0.42), (1.18, -0.24),
                                    (-0.25, -0.16)]), shade(metal, 0.8))  # brim
        # golden V crest (kuwagata)
        base = self.q(0.45, -1.02)
        for tip in ((1.25, -2.0), (-0.1, -2.1)):
            self.p.limb(base, self.q(*tip), 0.2 * self.r, 0.05 * self.r, look.accent)
        self.p.circle(base, 0.17 * self.r, look.accent)

    def ponytail(self) -> None:
        look = self.look
        self.face(blush=True)
        self.eyes(look.eye, "round")
        self.nose()
        self.mouth("smile")
        self.hair(look.hair, [(-150, 1.1), (-120, 1.16), (-90, 1.2), (-60, 1.2), (-30, 1.22),
                              (0, 1.24), (30, 1.2), (60, 1.1)],
                  strands=[((0.0, -0.95), (0.45, -0.82), (0.7, -0.05)),
                           ((0.4, -0.84), (0.85, -0.55), (1.02, -0.02)),
                           ((-0.3, -0.85), (0.1, -0.9), (0.25, -0.3))])
        fc = self.q(-0.38, -0.92)
        for i in range(5):
            a = i * 2 * math.pi / 5 + self.time * 0.5
            petal = (fc[0] + math.cos(a) * 0.24 * self.r, fc[1] + math.sin(a) * 0.24 * self.r)
            self.p.circle(petal, 0.18 * self.r, look.accent)
        self.p.circle(fc, 0.12 * self.r, (250, 210, 80), outline=False)

    def hood(self) -> None:
        look = self.look
        hood = self.qs([(-1.2, -0.15), (-0.75, -1.4), (0.5, -1.25), (1.18, -0.2), (1.08, 0.5),
                        (0.6, 1.0), (-0.9, 1.05)])
        self.p.poly_shaded(hood, look.hair)
        # shadowed face inside the hood
        shadow = self.qs([(-0.1, -0.7), (0.9, -0.45), (1.0, 0.45), (0.55, 0.95), (0.0, 0.7)])
        self.p.polygon(shadow, (16, 26, 20), outline=False)
        self.p.polygon(self.qs([(0.25, 0.6), (0.95, 0.42), (0.6, 0.92), (0.3, 0.95)]),
                       look.skin, outline=False)
        self.p.line(self.q(0.42, 0.72), self.q(0.82, 0.62), 0.05 * self.r, (40, 20, 30))
        self.p.polygon(self.qs([(0.5, 0.7), (0.56, 0.84), (0.6, 0.69)]), HIGHLIGHT, outline=False)
        glow = 0.85 + 0.15 * math.sin(self.time * 5)
        for ex, w in ((0.42, 0.34), (0.82, 0.18)):
            eye = self.qs([(ex - w / 2, 0.12), (ex + w / 2, 0.02), (ex + w * 0.3, 0.2)])
            self.p.polygon(eye, shade(look.eye, glow), outline=False)
            self.p.line(self.q(ex, 0.05), self.q(ex + 0.02, 0.18), 0.04 * self.r, (10, 10, 10))
        self.p.limb(self.q(0.5, -1.25), self.q(1.05, -0.45), 0.12 * self.r, 0.04 * self.r,
                    shade(look.hair, 1.3), outline=False, shaded=False)

    def spiky(self) -> None:
        look = self.look
        self.face()
        self.ear()
        self.eyes(look.eye, "normal", angry=1.0)
        self.nose()
        self.mouth("grin")
        self.hair(look.hair, [(-160, 1.4), (-128, 1.85), (-96, 1.95), (-62, 2.0), (-28, 1.9),
                              (5, 1.75), (38, 1.55), (68, 1.3)],
                  strands=[((0.15, -0.85), (0.5, -0.78), (0.48, -0.05)),
                           ((0.5, -0.8), (0.9, -0.55), (1.08, -0.1)),
                           ((-0.25, -0.9), (0.1, -0.9), (0.05, -0.3))])
        # forehead wrap
        self.p.poly_shaded(self.qs([(-0.95, -0.5), (0.95, -0.52), (0.99, -0.34),
                                    (-0.95, -0.3)]), look.accent)
        self.p.line(self.q(-0.92, -0.42), self.q(-1.6, -0.1 + math.sin(self.time * 8) * 0.1),
                    0.14 * self.r, look.accent)

    def goggles(self) -> None:
        look = self.look
        self.face(blush=True)
        self.eyes(look.eye, "round")
        self.nose()
        self.mouth("grin")
        self.hair(look.hair, [(-165, 1.15), (-135, 1.35), (-105, 1.3), (-75, 1.35), (-45, 1.3),
                              (-15, 1.3), (15, 1.25), (45, 1.15), (70, 1.05)],
                  strands=[((0.1, -0.85), (0.5, -0.8), (0.55, -0.1)),
                           ((0.55, -0.78), (0.92, -0.5), (1.02, 0.08)),
                           ((-0.2, -0.95), (0.15, -0.9), (0.15, -0.35))])
        # goggles pushed up on the forehead
        strap = self.qs([(-0.95, -0.72), (0.4, -0.95), (0.45, -0.78), (-0.92, -0.55)])
        self.p.polygon(strap, (50, 52, 64))
        for gx, gw in ((0.32, 0.26), (0.72, 0.18)):
            c = self.q(gx, -0.86)
            self.p.circle(c, gw * self.r, (230, 170, 60))
            self.p.circle(c, gw * 0.7 * self.r, look.accent, outline=False, shaded=True)
            self.p.circle((c[0] - gw * 0.25 * self.r * self.f, c[1] - gw * 0.25 * self.r),
                          gw * 0.2 * self.r, HIGHLIGHT, outline=False)

    def topknot(self) -> None:
        look = self.look
        self.face()
        self.ear()
        self.eyes(look.eye, "sharp", angry=0.7)
        self.nose()
        self.mouth()
        # scar across the near eye
        self.p.line(self.q(0.22, -0.18), self.q(0.62, 0.48), 0.05 * self.r, (200, 90, 100))
        self.hair(look.hair, [(-160, 1.1), (-130, 1.12), (-100, 1.14), (-70, 1.12), (-40, 1.1),
                              (-10, 1.08), (20, 1.06), (50, 1.05)],
                  strands=[((0.55, -0.75), (0.82, -0.55), (0.75, 0.35))], close=(-0.1, -0.1))
        # the topknot (chonmage) on top of the head
        knot_base = self.direction(-35, 0.95)
        self.p.limbs([(knot_base, self.direction(-20, 1.35), 0.32 * self.r, 0.26 * self.r),
                      (self.direction(-20, 1.35), self.direction(15, 1.45), 0.26 * self.r,
                       0.14 * self.r)], look.hair)
        self.p.line(self.direction(-30, 1.1), self.direction(-15, 1.12), 0.12 * self.r,
                    look.accent)

    def miko(self) -> None:
        look = self.look
        self.face(blush=True)
        self.eyes(look.eye, "round")
        self.nose()
        self.mouth("smile")
        self.hair(look.hair, [(a, 1.1) for a in range(-165, 70, 22)], close=(-0.3, 0.3))
        self.blunt_bangs(look.hair, depth=0.0)
        self.p.limbs([(self.q(-0.1, -0.3), self.q(0.0, 0.8), 0.32 * self.r, 0.24 * self.r),
                      (self.q(0.0, 0.8), self.q(0.1, 1.45), 0.24 * self.r, 0.06 * self.r)],
                     look.hair)
        # red hair ornament with bell
        orn = self.q(-0.55, -0.72)
        self.p.circle(orn, 0.16 * self.r, look.accent)
        self.p.limb(orn, self.q(-0.8, -0.2), 0.08 * self.r, 0.08 * self.r, look.accent)
        self.p.circle(self.q(-0.8, -0.15), 0.1 * self.r, (240, 200, 70))
