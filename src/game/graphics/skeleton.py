"""2D skeleton: body proportions, poses and forward kinematics.

Conventions (local coordinates, y points down, origin = between the feet):

* Limb angles are in degrees, measured from "hanging straight down".
  Positive angles rotate *forward* (towards the opponent), so for an arm
  ``0`` = down, ``90`` = pointing forward, ``180`` = straight up.
* The torso ``lean`` is measured from vertical; positive leans forward.
* ``facing`` (+1 right / -1 left) mirrors the forward direction.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, fields

Point = tuple[float, float]


@dataclass(frozen=True)
class Body:
    """Segment lengths and thicknesses derived from a character's size."""

    head_r: float
    neck: float
    torso: float
    thigh: float
    shin: float
    upper_arm: float
    forearm: float
    torso_w: float      # depth of the torso seen from the side
    hip_w: float
    limb_w: float       # thickness of upper arm / thigh
    fore_w: float       # thickness of forearm / shin

    @classmethod
    def build(cls, height: float, width: float, bulk: float = 1.0,
              arm_factor: float = 1.0) -> Body:
        """Proportions for a fighter ``height`` px tall and ``width`` px wide."""
        w = width * bulk
        # Heroic but realistic proportions: the head is about 1/7 of the
        # height, broad shoulders, long legs.
        return cls(
            head_r=height * 0.072,
            neck=height * 0.042,
            torso=height * 0.3,
            thigh=height * 0.26,
            shin=height * 0.258,
            upper_arm=height * 0.19 * arm_factor,
            forearm=height * 0.172 * arm_factor,
            torso_w=w * 0.7,
            hip_w=w * 0.5,
            limb_w=w * 0.22,
            fore_w=w * 0.17,
        )


@dataclass(frozen=True)
class Pose:
    """Joint angles of one animation frame (see module docstring)."""

    lean: float = 5.0
    head: float = 0.0
    hip_dx: float = 0.0
    f_thigh: float = 18.0
    f_shin: float = -4.0
    b_thigh: float = -18.0
    b_shin: float = -24.0
    f_upper: float = 45.0
    f_fore: float = 125.0
    b_upper: float = 20.0
    b_fore: float = 135.0

    def lerp(self, other: Pose, t: float) -> Pose:
        """Blend towards ``other`` by ``t`` (0 = self, 1 = other)."""
        t = max(0.0, min(1.0, t))
        values = {
            f.name: getattr(self, f.name) + (getattr(other, f.name) - getattr(self, f.name)) * t
            for f in fields(self)
        }
        return Pose(**values)

    def shifted(self, **delta: float) -> Pose:
        """Return a copy with the given angles *added*."""
        values = {f.name: getattr(self, f.name) + delta.get(f.name, 0.0) for f in fields(self)}
        return Pose(**values)


@dataclass(frozen=True)
class Joints:
    """Solved joint positions (local, already mirrored by ``facing``)."""

    hip: Point
    neck: Point
    shoulder_f: Point
    shoulder_b: Point
    head: Point
    elbow_f: Point
    hand_f: Point
    elbow_b: Point
    hand_b: Point
    knee_f: Point
    foot_f: Point
    knee_b: Point
    foot_b: Point

    def points(self) -> dict[str, Point]:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    def transformed(self, fn) -> Joints:  # noqa: ANN001 - simple mapping helper
        return Joints(**{k: fn(v) for k, v in self.points().items()})


def down(angle: float, length: float) -> Point:
    """Vector of a limb hanging from a joint (0 deg = straight down)."""
    rad = math.radians(angle)
    return math.sin(rad) * length, math.cos(rad) * length


def up(angle: float, length: float) -> Point:
    """Vector pointing upwards from a joint (0 deg = straight up)."""
    rad = math.radians(angle)
    return math.sin(rad) * length, -math.cos(rad) * length


def _add(a: Point, b: Point) -> Point:
    return a[0] + b[0], a[1] + b[1]


def solve(pose: Pose, body: Body, facing: int, ground_align: bool = True) -> Joints:
    """Forward kinematics: turn angles into joint positions.

    The skeleton is placed so that its lowest foot/knee touches ``y = 0``
    (the fighter's feet position in the game).
    """
    hip = (pose.hip_dx, 0.0)
    knee_f = _add(hip, down(pose.f_thigh, body.thigh))
    foot_f = _add(knee_f, down(pose.f_shin, body.shin))
    knee_b = _add(hip, down(pose.b_thigh, body.thigh))
    foot_b = _add(knee_b, down(pose.b_shin, body.shin))

    neck = _add(hip, up(pose.lean, body.torso))
    shoulder = _add(hip, up(pose.lean, body.torso * 0.9))
    shoulder_b = _add(shoulder, (-body.torso_w * 0.12, 0.0))
    head = _add(neck, up(pose.lean + pose.head, body.neck + body.head_r))

    elbow_f = _add(shoulder, down(pose.f_upper, body.upper_arm))
    hand_f = _add(elbow_f, down(pose.f_fore, body.forearm))
    elbow_b = _add(shoulder_b, down(pose.b_upper, body.upper_arm))
    hand_b = _add(elbow_b, down(pose.b_fore, body.forearm))

    joints = Joints(hip, neck, shoulder, shoulder_b, head, elbow_f, hand_f,
                    elbow_b, hand_b, knee_f, foot_f, knee_b, foot_b)

    if ground_align:
        lowest = max(knee_f[1], foot_f[1], knee_b[1], foot_b[1])
        joints = joints.transformed(lambda p: (p[0], p[1] - lowest))
    return joints.transformed(lambda p: (p[0] * facing, p[1]))


def rotate(joints: Joints, pivot: Point, degrees: float) -> Joints:
    """Rotate all joints around ``pivot`` (used for the K.O. fall)."""
    rad = math.radians(degrees)
    cos_a, sin_a = math.cos(rad), math.sin(rad)

    def fn(p: Point) -> Point:
        dx, dy = p[0] - pivot[0], p[1] - pivot[1]
        return pivot[0] + dx * cos_a - dy * sin_a, pivot[1] + dx * sin_a + dy * cos_a

    return joints.transformed(fn)
