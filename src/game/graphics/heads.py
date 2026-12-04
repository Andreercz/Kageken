"""Anime-style heads: face, big eyes and a hairstyle per character.

Heads are drawn in a three-quarter view looking towards ``facing``. Every
position is given in *head units* (``r`` = head radius) relative to the head
centre: ``x`` grows towards the front (the opponent), ``y`` downwards.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from src.game.graphics.looks import Color, Look, shade
from src.game.graphics.painter import Painter, Point, mix

EYE_WHITE = (250, 250, 255)
HIGHLIGHT = (255, 255, 255)
BLUSH = (255, 120, 140)

# Face silhouette: skull circle + jaw polygon (pointed anime chin).
SKULL = (-0.06, -0.1, 1.0)
JAW = ((-0.62, 0.05), (-0.42, 0.6), (0.3, 1.02), (0.58, 0.86), (0.88, 0.45), (0.97, 0.0))
# (white width, white height) per eye shape
EYE_SHAPES = {"round": (0.36, 0.44), "normal": (0.33, 0.34), "sharp": (0.36, 0.22)}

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
        sx, sy, sr = SKULL
        skull, jaw = self.q(sx, sy), self.qs(JAW)
        self.p.stroke_circle(skull, sr * self.r)
        self.p.stroke_poly(jaw)
        self.p.circle(skull, sr * self.r, skin, outline=False, shaded=True)
        self.p.polygon(jaw, skin, outline=False)
        # shadow at the back of the jaw / under the ear
        self.p.polygon(self.qs([(-0.62, 0.05), (-0.42, 0.6), (0.06, 0.86), (-0.12, 0.3)]),
                       shade(skin, 0.8), outline=False)
        if blush:
            self.p.ellipse(self.q(0.6, 0.52), 0.15 * self.r, 0.06 * self.r, mix(skin, BLUSH, 0.4))

    def ear(self) -> None:
        skin = self.look.skin
        self.p.ellipse(self.q(-0.2, 0.24), 0.15 * self.r, 0.22 * self.r, skin, outline=True)
        self.p.line(self.q(-0.2, 0.16), self.q(-0.22, 0.32), 0.05 * self.r, shade(skin, 0.7))

    def eyes(self, iris: Color, shape: str = "normal", brow: Color | None = None,
             angry: float = 0.0) -> None:
        """Near eye + narrower far eye, lashes and brows."""
        w, h = EYE_SHAPES[shape]
        for ex, squeeze in ((0.42, 1.0), (0.85, 0.42)):
            self._eye(ex, 0.2, w * squeeze, h, iris, shape)
        brow = brow or self.look.hair
        lift = 0.06 if shape == "round" else 0.0
        bw = 0.07 * self.r
        self.p.line(self.q(0.24, 0.0 - h / 2 - 0.1 - lift - angry * 0.06),
                    self.q(0.6, 0.0 - h / 2 - 0.08 - lift + angry * 0.06), bw, brow)
        self.p.line(self.q(0.78, 0.0 - h / 2 - 0.07 - lift + angry * 0.04),
                    self.q(0.92, 0.0 - h / 2 - 0.05 - lift + angry * 0.06), bw * 0.8, brow)

    def _eye(self, ex: float, ey: float, w: float, h: float, iris: Color, shape: str) -> None:
        r, p = self.r, self.p
        p.ellipse(self.q(ex, ey), w / 2 * r, h / 2 * r, EYE_WHITE)
        iw, ih = w * 0.66, h * 0.96
        ix = ex + w * 0.08
        p.ellipse(self.q(ix, ey + h * 0.02), iw / 2 * r, ih / 2 * r, shade(iris, 0.5))
        p.ellipse(self.q(ix, ey + h * 0.14), iw / 2 * 0.8 * r, ih / 2 * 0.62 * r, iris)
        p.ellipse(self.q(ix, ey + h * 0.04), iw * 0.2 * r, ih * 0.22 * r, shade(iris, 0.22))
        p.circle(self.q(ix - iw * 0.18, ey - h * 0.18), max(w, h) * 0.13 * r, HIGHLIGHT,
                 outline=False)
        p.circle(self.q(ix + iw * 0.2, ey + h * 0.26), max(w, h) * 0.06 * r, HIGHLIGHT,
                 outline=False)
        # upper lash line, thicker towards the outer corner
        lash, lw = self.look.outline, 0.075 * r * (1.25 if shape == "round" else 1.0)
        top = ey - h / 2
        p.limb(self.q(ex - w / 2 - 0.04, top + h * 0.3), self.q(ex, top - 0.01), lw * 1.3, lw,
               lash, outline=False, shaded=False)
        p.limb(self.q(ex, top - 0.01), self.q(ex + w / 2 + 0.02, top + h * 0.22), lw, lw * 0.7,
               lash, outline=False, shaded=False)
        if shape == "round":
            p.line(self.q(ex - w / 2 + 0.03, ey + h / 2), self.q(ex + w / 2 - 0.04, ey + h / 2),
                   0.03 * r, shade(self.look.skin, 0.55))

    def mouth(self, kind: str = "neutral") -> None:
        dark = shade(self.look.skin, 0.4)
        if kind == "grin":
            self.p.polygon(self.qs([(0.5, 0.64), (0.82, 0.6), (0.72, 0.76)]), (120, 30, 40))
            self.p.line(self.q(0.53, 0.645), self.q(0.8, 0.61), 0.05 * self.r, HIGHLIGHT)
        elif kind == "smile":
            self.p.line(self.q(0.58, 0.66), self.q(0.68, 0.7), 0.05 * self.r, dark)
            self.p.line(self.q(0.68, 0.7), self.q(0.78, 0.65), 0.05 * self.r, dark)
        else:
            self.p.line(self.q(0.58, 0.68), self.q(0.76, 0.66), 0.05 * self.r, dark)

    def nose(self) -> None:
        self.p.line(self.q(0.97, 0.32), self.q(0.91, 0.42), 0.045 * self.r,
                    shade(self.look.skin, 0.62))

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
        bangs = [self.qs(s) for s in strands]
        self.p.stroke_poly(cap)
        for strand in bangs:
            self.p.stroke_poly(strand)
        self.p.poly_shaded(cap, color, outline=False, depth=0.84)
        for strand in bangs:
            self.p.polygon(strand, color, outline=False)
            # crease line between strands
            self.p.line(strand[0], strand[2], 0.035 * self.r, shade(color, 0.62))
        if shine:  # the typical anime "angel ring" highlight
            light = shade(color, 1.45)
            for angle in (-30.0, -8.0, 14.0):
                self.p.line(self.direction(angle, 0.64), self.direction(angle + 5, 0.84),
                            0.08 * self.r, light)

    def blunt_bangs(self, color: Color, depth: float = 0.05) -> None:
        """Straight-cut fringe (hime cut)."""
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
