"""Anatomical shapes: limb width profiles, fists and feet.

Limbs are not plain tubes: an upper arm is widest at the deltoid and has a
biceps bulge, a forearm is thick below the elbow and thin at the wrist, the
calf bulges at the back of the shin. Clothing (gi trousers, sleeves) hides
the muscles and is drawn with softer, wider profiles.

All profiles are lists of ``(t, half width +normal, half width -normal)``
for :meth:`Painter.shaped_limbs`. ``back`` tells which side is the back of
the limb so muscles bulge on the correct side when the fighter turns.
"""

from __future__ import annotations

import math

from src.game.graphics.painter import Point, Profile
from src.game.graphics.skeleton import Body


def _sided(rows: list[tuple[float, float, float]], back_positive: bool) -> Profile:
    """Rows are (t, front, back); map them to (+normal, -normal)."""
    if back_positive:
        return [(t, back, front) for t, front, back in rows]
    return list(rows)


def back_is_positive(a: Point, b: Point, facing: int) -> bool:
    """Is the +normal side of the bone a->b the fighter's back side?"""
    nx = -(b[1] - a[1])   # x component of the +normal (only the sign matters)
    return (nx * facing) < 0 if abs(nx) > 1e-6 else facing > 0


# --- legs ----------------------------------------------------------------------------
def thigh(body: Body, back: bool, clothed: bool = True) -> Profile:
    w = body.limb_w
    if clothed:   # loose gi trousers
        rows = [(0.0, 0.54 * w, 0.52 * w), (0.35, 0.52 * w, 0.5 * w),
                (0.75, 0.44 * w, 0.42 * w), (1.0, 0.38 * w, 0.38 * w)]
    else:         # quadriceps in front, hamstring behind
        rows = [(0.0, 0.5 * w, 0.48 * w), (0.3, 0.54 * w, 0.44 * w),
                (0.75, 0.4 * w, 0.37 * w), (1.0, 0.33 * w, 0.33 * w)]
    return _sided(rows, back)


def shin(body: Body, back: bool, clothed: bool = True) -> Profile:
    w = body.limb_w
    if clothed:   # trousers gathered at the ankle
        rows = [(0.0, 0.38 * w, 0.38 * w), (0.35, 0.37 * w, 0.42 * w),
                (0.82, 0.3 * w, 0.32 * w), (1.0, 0.25 * w, 0.25 * w)]
    else:         # calf muscle at the back
        rows = [(0.0, 0.33 * w, 0.33 * w), (0.3, 0.33 * w, 0.47 * w),
                (0.7, 0.26 * w, 0.29 * w), (1.0, 0.2 * w, 0.2 * w)]
    return _sided(rows, back)


# --- arms ----------------------------------------------------------------------------
def upper_arm(body: Body, back: bool, clothed: bool) -> Profile:
    w = body.limb_w
    if clothed:
        rows = [(0.0, 0.44 * w, 0.44 * w), (0.4, 0.42 * w, 0.42 * w),
                (1.0, 0.34 * w, 0.34 * w)]
    else:         # deltoid at the shoulder, biceps / triceps
        rows = [(0.0, 0.44 * w, 0.44 * w), (0.18, 0.48 * w, 0.44 * w),
                (0.5, 0.42 * w, 0.38 * w), (0.85, 0.32 * w, 0.32 * w),
                (1.0, 0.29 * w, 0.29 * w)]
    return _sided(rows, back)


def forearm(body: Body, back: bool, clothed: bool) -> Profile:
    w = body.fore_w
    if clothed:
        rows = [(0.0, 0.46 * w, 0.46 * w), (0.5, 0.43 * w, 0.43 * w),
                (1.0, 0.36 * w, 0.36 * w)]
    else:         # thick below the elbow, slim wrist
        rows = [(0.0, 0.44 * w, 0.44 * w), (0.22, 0.5 * w, 0.46 * w),
                (0.75, 0.34 * w, 0.32 * w), (1.0, 0.28 * w, 0.28 * w)]
    return _sided(rows, back)


# --- hands and feet ------------------------------------------------------------------
# Fist in (along the forearm, across) units of the fist size; +across = thumb side.
FIST = [(-0.35, -0.42), (0.25, -0.5), (0.62, -0.42), (0.74, -0.12), (0.72, 0.28),
        (0.5, 0.5), (-0.05, 0.52), (-0.38, 0.32)]
KNUCKLES = [(0.5, -0.32), (0.56, -0.08), (0.56, 0.16)]
THUMB = ((-0.05, 0.42), (0.42, 0.3))

# Foot in (forward, down) units of the foot size; the ankle joint is (0, 0).
FOOT = [(-0.42, -0.62), (0.2, -0.66), (0.62, -0.2), (1.22, -0.06), (1.42, 0.06),
        (1.38, 0.2), (-0.44, 0.2), (-0.56, -0.05)]
SOLE = [(-0.44, 0.2), (1.38, 0.2), (1.36, 0.1), (-0.5, 0.1)]


def fist_points(elbow: Point, hand: Point, size: float, facing: int
                ) -> tuple[list[Point], list[Point], tuple[Point, Point]]:
    """Fist outline, knuckle points and thumb segment, aligned with the forearm."""
    dx, dy = hand[0] - elbow[0], hand[1] - elbow[1]
    n = math.hypot(dx, dy) or 1.0
    ux, uy = dx / n, dy / n
    # the thumb points upwards / towards the opponent
    px, py = -uy, ux
    if py > 0 or (abs(py) < 1e-6 and px * facing < 0):
        px, py = -px, -py

    def at(a: float, c: float) -> Point:
        return (hand[0] + (ux * a + px * c) * size, hand[1] + (uy * a + py * c) * size)

    return ([at(a, c) for a, c in FIST], [at(a, c) for a, c in KNUCKLES],
            (at(*THUMB[0]), at(*THUMB[1])))


def foot_points(knee: Point, ankle: Point, size: float, facing: int
                ) -> tuple[list[Point], list[Point]]:
    """Foot outline and sole, oriented by the shin (toes point forward)."""
    dx, dy = ankle[0] - knee[0], ankle[1] - knee[1]
    n = math.hypot(dx, dy) or 1.0
    downx, downy = dx / n, dy / n                 # along the shin towards the ground
    fx, fy = facing * downy, -facing * downx      # perpendicular, towards the toes
    # lift so that the sole (not the ankle) touches the ground when standing
    lift = 0.2 * size

    def at(f: float, d: float) -> Point:
        return (ankle[0] + (fx * f + downx * d) * size - downx * lift,
                ankle[1] + (fy * f + downy * d) * size - downy * lift)

    return [at(f, d) for f, d in FOOT], [at(f, d) for f, d in SOLE]
