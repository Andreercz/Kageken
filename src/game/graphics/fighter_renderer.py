"""Draws a fighter as an animated anime-style figure.

Slim tapered limbs, a big head with large eyes and spiky hair, a dark outline
and hard cel shadows (see :mod:`painter` and :mod:`heads`). The figure is
drawn at a higher resolution onto an off-screen canvas and smoothly scaled
down, which gives anti-aliased edges. Poses are chosen from
the fighter's state (idle, walk, jump, crouch, block, attack, hit, K.O.) and
blended over the frames of an attack.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pygame

from src.game import gfx, settings
from src.game.attacks import GETUP_FRAMES, AttackType
from src.game.graphics import anatomy, effects
from src.game.graphics.heads import Head
from src.game.graphics.looks import Color, Look, look_for, shade
from src.game.graphics.painter import Painter, Profile
from src.game.graphics.skeleton import Body, Joints, Point, Pose, rotate, solve

if TYPE_CHECKING:
    from src.game.characters import CharacterStats
    from src.game.fighter import Fighter

SUPERSAMPLE = 2            # canvas pixels per output pixel (anti-aliasing)
CROP_MARGIN = 0.55         # free space around the joints, in body heights
BACK_SHADE = 0.74          # far limbs are drawn darker

# --- Poses ---------------------------------------------------------------------------
STANCE = Pose()
CROUCH = Pose(lean=30, f_thigh=100, f_shin=-25, b_thigh=60, b_shin=-90,
              f_upper=55, f_fore=135, b_upper=35, b_fore=145)
JUMP_UP = Pose(lean=8, f_thigh=80, f_shin=-30, b_thigh=25, b_shin=-75,
               f_upper=70, f_fore=150, b_upper=110, b_fore=160)
JUMP_DOWN = Pose(lean=4, f_thigh=35, f_shin=-5, b_thigh=-12, b_shin=-35,
                 f_upper=95, f_fore=120, b_upper=-30, b_fore=10)
BLOCK = Pose(lean=-6, f_thigh=24, f_shin=-4, b_thigh=-26, b_shin=-30,
             f_upper=80, f_fore=168, b_upper=62, b_fore=162)
CROUCH_BLOCK = replace(CROUCH, f_upper=85, f_fore=170, b_upper=70, b_fore=165)
HURT = Pose(lean=-24, head=-15, f_thigh=12, f_shin=-8, b_thigh=-26, b_shin=-32,
            f_upper=-25, f_fore=15, b_upper=110, b_fore=155)
TUCK = Pose(lean=24, head=10, f_thigh=125, f_shin=-15, b_thigh=105, b_shin=-30,
            f_upper=70, f_fore=160, b_upper=55, b_fore=150)
LIMP = Pose(lean=-10, head=-20, f_thigh=8, f_shin=4, b_thigh=-6, b_shin=-4,
            f_upper=-20, f_fore=-10, b_upper=150, b_fore=170)
# Body hit: doubled over instead of the head snapping back.
HURT_LOW = Pose(lean=34, head=12, f_thigh=28, f_shin=-10, b_thigh=-22, b_shin=-36,
                f_upper=15, f_fore=55, b_upper=28, b_fore=80)
# Knockdown: thrown through the air, lying, kneeling up again.
FALL = Pose(lean=-28, head=-22, f_thigh=45, f_shin=15, b_thigh=12, b_shin=-25,
            f_upper=150, f_fore=175, b_upper=115, b_fore=150)
GETUP = Pose(lean=28, head=6, f_thigh=95, f_shin=-12, b_thigh=40, b_shin=-95,
             f_upper=25, f_fore=70, b_upper=10, b_fore=60)
# Victory poses: 0 = fist in the air (default), 1 = bow, 2 = both fists up.
VICTORY_POSES = (
    Pose(lean=-4, head=-8, f_thigh=14, f_shin=-2, b_thigh=-14, b_shin=-6,
         f_upper=172, f_fore=182, b_upper=-12, b_fore=25),            # fist in the air
    Pose(lean=26, head=24, f_thigh=6, f_shin=0, b_thigh=-6, b_shin=0,
         f_upper=35, f_fore=150, b_upper=45, b_fore=140),              # bow, fist in palm
    Pose(lean=-6, head=-10, f_thigh=22, f_shin=-4, b_thigh=-22, b_shin=-6,
         f_upper=148, f_fore=158, b_upper=212, b_fore=200),            # both fists up (V)
)
VICTORY_STYLE = {"Raiko": 1, "Mei": 1, "Kuro": 1, "Ren": 2, "Tetsu": 2, "Sora": 2}

# (windup, strike) per basic attack
ATTACK_POSES: dict[AttackType, tuple[Pose, Pose]] = {
    AttackType.LIGHT: (
        STANCE.shifted(f_upper=-15, f_fore=20),
        Pose(lean=10, f_upper=90, f_fore=90, b_upper=30, b_fore=140),
    ),
    AttackType.HEAVY: (
        Pose(lean=-6, f_upper=70, f_fore=130, b_upper=-35, b_fore=70),
        Pose(lean=20, f_thigh=30, f_shin=-2, b_thigh=-36, b_shin=-32,
             f_upper=15, f_fore=70, b_upper=95, b_fore=92),
    ),
    AttackType.KICK: (
        Pose(lean=-4, f_thigh=85, f_shin=-5, f_upper=50, f_fore=120, b_upper=10, b_fore=90),
        Pose(lean=-20, f_thigh=92, f_shin=92, b_thigh=-4, b_shin=-6,
             f_upper=35, f_fore=100, b_upper=-25, b_fore=30),
    ),
}

# (windup, strike) for attacks with their own animation (AttackData.move)
MOVE_POSES: dict[str, tuple[Pose, Pose]] = {
    "cross": (
        Pose(lean=6, f_upper=70, f_fore=150, b_upper=35, b_fore=100),
        Pose(lean=22, f_thigh=30, f_shin=-4, b_thigh=-34, b_shin=-50,
             f_upper=40, f_fore=150, b_upper=92, b_fore=90),
    ),
    "uppercut": (
        Pose(lean=22, f_thigh=50, f_shin=-15, b_thigh=-30, b_shin=-75,
             f_upper=15, f_fore=50, b_upper=40, b_fore=140),
        Pose(lean=-10, head=-12, f_thigh=20, f_shin=-2, b_thigh=-24, b_shin=-26,
             f_upper=170, f_fore=178, b_upper=30, b_fore=120),
    ),
    "spin_kick": (
        Pose(lean=-5, f_thigh=100, f_shin=-10, b_thigh=-10, b_shin=-15,
             f_upper=60, f_fore=140, b_upper=30, b_fore=130),
        Pose(lean=-35, f_thigh=115, f_shin=118, b_thigh=-4, b_shin=-8,
             f_upper=60, f_fore=110, b_upper=-40, b_fore=0),
    ),
    "sweep": (
        Pose(lean=35, f_thigh=110, f_shin=-30, b_thigh=60, b_shin=-90,
             f_upper=40, f_fore=120, b_upper=20, b_fore=110),
        Pose(lean=40, f_thigh=82, f_shin=88, b_thigh=60, b_shin=-90,
             f_upper=10, f_fore=25, b_upper=-30, b_fore=20),
    ),
    "air_kick": (
        Pose(lean=10, f_thigh=110, f_shin=0, b_thigh=70, b_shin=-60,
             f_upper=100, f_fore=160, b_upper=-20, b_fore=40),
        Pose(lean=-18, f_thigh=60, f_shin=62, b_thigh=50, b_shin=-90,
             f_upper=130, f_fore=160, b_upper=-60, b_fore=-30),
    ),
}

SPECIAL_POSES: dict[str, tuple[Pose, Pose]] = {
    "afterimage": (
        Pose(lean=18, f_thigh=45, f_shin=-15, b_thigh=-40, b_shin=-62,
             f_upper=20, f_fore=40, b_upper=-40, b_fore=10),
        Pose(lean=38, f_thigh=55, f_shin=15, b_thigh=-55, b_shin=-45,
             f_upper=95, f_fore=92, b_upper=-70, b_fore=-55),
    ),
    "lightning": (
        Pose(lean=-12, f_upper=172, f_fore=185, b_upper=160, b_fore=180),
        Pose(lean=30, f_thigh=40, f_shin=0, b_thigh=-35, b_shin=-42,
             f_upper=80, f_fore=55, b_upper=72, b_fore=48),
    ),
    "ice": (
        Pose(lean=-6, f_upper=25, f_fore=95, b_upper=15, b_fore=100),
        Pose(lean=12, f_thigh=26, b_thigh=-26, f_upper=92, f_fore=88, b_upper=86, b_fore=84),
    ),
    "quake": (
        Pose(lean=-10, f_upper=165, f_fore=175, b_upper=155, b_fore=170),
        Pose(lean=55, f_thigh=55, f_shin=-10, b_thigh=-50, b_shin=-62,
             f_upper=22, f_fore=8, b_upper=16, b_fore=2),
    ),
    "crescent": (
        Pose(lean=15, f_thigh=70, f_shin=-22, b_thigh=30, b_shin=-55,
             f_upper=20, f_fore=40, b_upper=-20, b_fore=20),
        Pose(lean=-25, f_thigh=165, f_shin=172, b_thigh=-10, b_shin=-15,
             f_upper=-40, f_fore=-20, b_upper=120, b_fore=150),
    ),
    "serpent": (
        Pose(lean=-8, f_upper=-15, f_fore=75, b_upper=30, b_fore=120),
        Pose(lean=22, f_thigh=40, f_shin=-4, b_thigh=-40, b_shin=-40,
             f_upper=92, f_fore=90, b_upper=30, b_fore=60),
    ),
    "fire": (
        Pose(lean=-8, f_thigh=30, b_thigh=-30, b_shin=-34,
             f_upper=-35, f_fore=60, b_upper=-40, b_fore=55),
        Pose(lean=16, f_thigh=38, f_shin=-2, b_thigh=-38, b_shin=-36,
             f_upper=92, f_fore=96, b_upper=84, b_fore=92),
    ),
    "wind": (
        Pose(lean=10, f_thigh=60, f_shin=-40, b_thigh=-10, b_shin=-30,
             f_upper=30, f_fore=120, b_upper=-30, b_fore=40),
        Pose(lean=-22, f_thigh=105, f_shin=100, b_thigh=-12, b_shin=-14,
             f_upper=-30, f_fore=10, b_upper=130, b_fore=160),
    ),
    "slash": (
        Pose(lean=28, f_thigh=45, f_shin=-10, b_thigh=-40, b_shin=-55,
             f_upper=-20, f_fore=40, b_upper=-10, b_fore=40),
        Pose(lean=32, f_thigh=60, f_shin=10, b_thigh=-55, b_shin=-48,
             f_upper=100, f_fore=100, b_upper=-40, b_fore=-20),
    ),
    "talisman": (
        Pose(lean=-6, f_upper=150, f_fore=175, b_upper=40, b_fore=110),
        Pose(lean=14, f_thigh=30, b_thigh=-30, f_upper=95, f_fore=92, b_upper=-20, b_fore=60),
    ),
}

LEG_FIELDS = ("f_thigh", "f_shin", "b_thigh", "b_shin")

POSE_BLEND = 0.38          # share of the way to the target pose per frame (smoothing)
BOUNCE_HZ = 1.3            # fighting-stance bounce frequency
FLIP_SPEED = 150.0         # horizontal speed from which a jump becomes a somersault
SMEAR_WIDTH = {AttackType.LIGHT: 6, AttackType.HEAVY: 11, AttackType.KICK: 9}
DUST_LIFE = 0.45           # seconds


def attack_progress(fighter: Fighter) -> tuple[str, float]:
    """Phase (``startup``/``active``/``recovery``) and progress 0..1 within it."""
    attack = fighter.attack
    assert attack is not None
    frame = fighter.attack_frame
    if frame < attack.startup:
        return "startup", frame / max(1, attack.startup)
    if frame < attack.startup + attack.active:
        return "active", (frame - attack.startup) / max(1, attack.active)
    rec = frame - attack.startup - attack.active
    return "recovery", rec / max(1, attack.recovery)


def supersample_factor(out_scale: float) -> float:
    """Less supersampling at very high resolutions (keeps frames fast)."""
    if out_scale <= 2.5:
        return SUPERSAMPLE
    if out_scale <= 4.0:
        return 1.5
    return 1.0      # 4+ pixels per unit: edges are already smooth enough


def _ease(t: float) -> float:
    return t * t * (3 - 2 * t)


@dataclass
class _Dust:
    x: float
    y: float
    direction: float
    age: float = 0.0


@dataclass
class _Afterimage:
    image: pygame.Surface
    pos: tuple[float, float]
    life: int


class FighterRenderer:
    """Renders one fighter; keeps small animation state (trails, K.O. fall)."""

    AFTERIMAGE_LIFE = 12

    def __init__(self, stats: CharacterStats, zoom: float = 1.0) -> None:
        """Create a renderer; ``zoom`` > 1 draws a bigger showcase figure."""
        self.stats = stats
        self.zoom = zoom
        self.look: Look = look_for(stats)
        self.body = Body.build(stats.height, stats.width, self.look.bulk, self.look.arm_factor)
        self.cw = int(stats.height * 2.6)
        self.ch = int(stats.height * 1.7)
        self.origin = (self.cw / 2, self.ch - 10)
        self.scale_key = gfx.SCALE                  # resolution this renderer was made for
        self.out_scale = gfx.SCALE * zoom           # output pixels per body unit
        self.ss = self.out_scale * supersample_factor(self.out_scale)  # canvas pixels/unit
        self.canvas = pygame.Surface((round(self.cw * self.ss), round(self.ch * self.ss)),
                                     pygame.SRCALPHA)
        self.ko_angle = 0.0
        self.afterimages: deque[_Afterimage] = deque(maxlen=6)
        self.trail: deque[Point] = deque(maxlen=9)
        self.joints_world: Joints | None = None
        self._frame = 0
        self._blade_drawn = False
        self._pose: Pose | None = None         # smoothed pose of the last frame
        self._was_on_ground = True
        self._squash = 0.0                     # > 0 squashed (landing), < 0 stretched
        self.dust: list[_Dust] = []
        self.paint = Painter(self.canvas, self.origin, self.ss, self.look.outline)

    # ================================================================== poses
    def pose_for(self, f: Fighter) -> Pose:
        """Choose the pose for the fighter's current state."""
        from src.game.fighter import FighterState

        t = f.anim_time
        breathe = math.sin(t * 3.2)
        # Fighting-game stance: knees spring rhythmically, fists bob with them.
        bounce = (1 - math.cos(t * math.tau * BOUNCE_HZ)) / 2
        stance = STANCE.shifted(lean=breathe * 1.5 + bounce * 2, f_thigh=bounce * 9,
                                f_shin=-bounce * 12, b_thigh=-bounce * 3, b_shin=-bounce * 14,
                                f_upper=bounce * 4, f_fore=breathe * 4 + bounce * 6,
                                b_fore=breathe * 3 + bounce * 5)

        if f.state == FighterState.KO:
            return LIMP
        if f.knocked_down:
            if not f.on_ground:
                return FALL
            if f.getting_up:
                return GETUP.lerp(stance, _ease(1 - f.stun_frames / GETUP_FRAMES))
            return LIMP
        if f.state == FighterState.HITSTUN:
            shake = math.sin(t * 70) * min(1.0, f.stun_frames / 12)
            hurt = HURT if f.last_hit_high else HURT_LOW
            return hurt.shifted(hip_dx=shake * 2.5, head=shake * 6)
        if f.victorious and f.on_ground and f.attack is None:
            victory = VICTORY_POSES[VICTORY_STYLE.get(self.stats.name, 0)]
            return victory.shifted(lean=breathe * 1.5, f_fore=math.sin(t * 5) * 6,
                                   b_fore=math.sin(t * 5 + 1) * 6)
        inp = f.last_input
        holding_back = (inp.left and f.facing > 0) or (inp.right and f.facing < 0)
        if f.state == FighterState.BLOCKSTUN:
            return CROUCH_BLOCK if f.crouching else BLOCK
        if f.attack is not None:
            return self._attack_pose(f, stance)
        if not f.on_ground:
            if self._flipping(f):
                return TUCK
            return JUMP_UP.lerp(JUMP_DOWN, (f.vy + 400) / 900)
        if f.crouching:
            if holding_back:
                return CROUCH_BLOCK
            return CROUCH.shifted(lean=breathe)
        if f.state == FighterState.WALK:
            return self._walk_pose(f, stance, backwards=holding_back)
        return stance

    def _walk_pose(self, f: Fighter, stance: Pose, backwards: bool) -> Pose:
        stride = self.body.thigh * 2.2
        phase = f.walk_distance / stride * math.pi * 2
        if backwards:
            phase = -phase
        s, c = math.sin(phase), math.cos(phase)
        guard = BLOCK if backwards else stance
        return replace(
            guard,
            lean=guard.lean + (2 if not backwards else 0),
            f_thigh=stance.f_thigh + 24 * s,
            b_thigh=stance.b_thigh - 24 * s,
            f_shin=stance.f_thigh + 24 * s - 12 - 22 * max(0.0, c),
            b_shin=stance.b_thigh - 24 * s - 12 - 22 * max(0.0, -c),
            # arms swing against the legs, the head bobs with every step
            f_upper=guard.f_upper - (0 if backwards else 12 * s),
            b_upper=guard.b_upper + (0 if backwards else 12 * s),
            head=guard.head + 3 * abs(c),
        )

    @staticmethod
    def _turned_away(f: Fighter) -> bool:
        """Spinning kick: the back is turned to the opponent mid wind-up."""
        if f.attack is None or f.attack.move != "spin_kick":
            return False
        phase, p = attack_progress(f)
        return phase == "startup" and 0.3 < p < 0.8

    @staticmethod
    def _flipping(f: Fighter) -> bool:
        """A fast jump without attack becomes a somersault."""
        from src.game.fighter import FighterState

        return (not f.on_ground and f.attack is None and f.state == FighterState.JUMP
                and abs(f.vx) > FLIP_SPEED)

    def _smoothed_pose(self, f: Fighter) -> Pose:
        """Blend towards the target pose so state changes never snap.

        Attacks and hits stay instant (they must read clearly); everything
        else - walking, jumping, crouching, recovering - is eased.
        """
        from src.game.fighter import FighterState

        target = self.pose_for(f)
        snap = (self._pose is None or f.attack is not None
                or f.state in (FighterState.HITSTUN, FighterState.KO))
        self._pose = target if snap or self._pose is None else self._pose.lerp(target,
                                                                              POSE_BLEND)
        return self._pose

    def _update_motion(self, f: Fighter) -> None:
        """Squash & stretch and dust puffs on take-off and landing."""
        if f.on_ground and not self._was_on_ground:
            self._squash = 1.0
            self._puff(f, 4 if f.knocked_down else 2)
        elif not f.on_ground and self._was_on_ground and f.vy < 0:
            self._squash = -0.8
            self._puff(f, 1)
        elif f.on_ground and f.attack is not None and f.attack.lunge > 0 \
                and f.attack_frame == 1:
            self._puff(f, 1, behind=True)
        self._was_on_ground = f.on_ground
        self._squash *= 0.78
        if abs(self._squash) < 0.02:
            self._squash = 0.0

    def _puff(self, f: Fighter, count: int, behind: bool = False) -> None:
        for k in range(count):
            direction = -f.facing if behind else (-1 if k == 0 else 1)
            self.dust.append(_Dust(f.x + direction * 10, settings.GROUND_Y - 4, direction))

    def _attack_pose(self, f: Fighter, stance: Pose) -> Pose:
        attack = f.attack
        assert attack is not None
        if attack.kind == AttackType.SPECIAL:
            windup, strike = SPECIAL_POSES.get(self.look.special_fx, SPECIAL_POSES["afterimage"])
        elif attack.move in MOVE_POSES:
            windup, strike = MOVE_POSES[attack.move]
        else:
            windup, strike = ATTACK_POSES[attack.kind]
        phase, p = attack_progress(f)
        if phase == "startup":
            pose = stance.lerp(windup, _ease(p))
        elif phase == "active":
            pose = windup.lerp(strike, _ease(min(1.0, p * 3 + 0.4)))
        else:
            pose = strike.lerp(stance, _ease(p))
        # Punches while crouching keep the crouched legs.
        if f.crouching and attack.kind in (AttackType.LIGHT, AttackType.HEAVY) \
                and not attack.move:
            pose = replace(pose, **{name: getattr(CROUCH, name) for name in LEG_FIELDS},
                           lean=pose.lean + 18)
        return pose

    # ================================================================ drawing
    def _chain(self, anchor: Point, count: int, seg: float, base: float, facing: int,
               time: float, amp: float, speed: float, w0: float, w1: float,
               color: Color, phase: float = 0.0) -> list[Point]:
        """Flowing chain of segments (scarf, hair, ribbons). Returns the points."""
        points = [anchor]
        x, y = anchor
        for i in range(count):
            angle = math.radians(base + amp * math.sin(time * speed + i * 0.9 + phase))
            x += -facing * math.sin(angle) * seg
            y += math.cos(angle) * seg
            points.append((x, y))
        widths = [w0 + (w1 - w0) * i / count for i in range(count + 1)]
        self.paint.limbs([(points[i], points[i + 1], widths[i], widths[i + 1])
                          for i in range(count)], color)
        return points

    # ----------------------------------------------------------------- parts
    def _draw_leg(self, j: Joints, front: bool, facing: int) -> None:
        look, b, paint = self.look, self.body, self.paint
        k = 1.0 if front else BACK_SHADE
        hip, knee, foot = (j.hip, j.knee_f, j.foot_f) if front else (j.hip, j.knee_b, j.foot_b)
        pants = shade(look.pants, k)
        if "hakama" in look.extras:   # wide pleated trousers
            hw = b.hip_w
            wide: Profile = [(0.0, 0.34 * hw, 0.34 * hw), (0.6, 0.34 * hw, 0.34 * hw),
                             (1.0, 0.36 * hw, 0.36 * hw)]
            flare: Profile = [(0.0, 0.36 * hw, 0.36 * hw), (0.7, 0.4 * hw, 0.4 * hw),
                              (1.0, 0.44 * hw, 0.44 * hw)]
            paint.shaped_limbs([(hip, knee, wide), (knee, foot, flare)], pants)
            self._draw_foot(knee, foot, facing, k)
            for off in (-0.18, 0.12):
                paint.line((knee[0] + facing * hw * off, knee[1]),
                           (foot[0] + facing * hw * off * 1.6, foot[1] - 1.5), 0.7,
                           shade(pants, 0.62))
            return
        back = anatomy.back_is_positive(hip, knee, facing)
        back_shin = anatomy.back_is_positive(knee, foot, facing)
        paint.shaped_limbs([(hip, knee, anatomy.thigh(b, back)),
                            (knee, foot, anatomy.shin(b, back_shin))], pants)
        self._draw_foot(knee, foot, facing, k)
        # fabric folds at the knee and the gathered ankle
        fold = shade(pants, 0.72)
        kx, ky = knee
        sx, sy = foot[0] - kx, foot[1] - ky
        paint.line((kx + sx * 0.08 - facing * 1.2, ky + sy * 0.08),
                   (kx + sx * 0.22 + facing * 1.4, ky + sy * 0.2), 0.6, fold)
        paint.line((kx + sx * 0.9 - facing * 1.6, ky + sy * 0.9),
                   (kx + sx * 0.9 + facing * 1.6, ky + sy * 0.9), 0.8, fold)

    def _draw_arm(self, j: Joints, front: bool) -> None:
        look, b, paint = self.look, self.body, self.paint
        k = 1.0 if front else BACK_SHADE
        if front:
            shoulder, elbow, hand = j.shoulder_f, j.elbow_f, j.hand_f
        else:
            shoulder, elbow, hand = j.shoulder_b, j.elbow_b, j.hand_b
        facing = 1 if j.shoulder_f[0] >= j.shoulder_b[0] else -1
        bare_upper = look.bare_arms or "vest" in look.extras
        upper = look.skin if bare_upper else look.outfit
        bare_fore = look.glove == look.skin
        paint.shaped_limbs(
            [(shoulder, elbow, anatomy.upper_arm(
                b, anatomy.back_is_positive(shoulder, elbow, facing), not bare_upper))],
            shade(upper, k))
        paint.shaped_limbs(
            [(elbow, hand, anatomy.forearm(
                b, anatomy.back_is_positive(elbow, hand, facing), not bare_fore))],
            shade(look.glove, k))
        if bare_upper:   # muscle definition: line between biceps and deltoid
            ex, ey = elbow[0] - shoulder[0], elbow[1] - shoulder[1]
            paint.line((shoulder[0] + ex * 0.25, shoulder[1] + ey * 0.25),
                       (shoulder[0] + ex * 0.42, shoulder[1] + ey * 0.42), 0.5,
                       shade(upper, 0.66 * k))
        if "wraps" in look.extras:      # bandage stripes on the forearm
            for t in (0.3, 0.55, 0.8):
                c = (elbow[0] + (hand[0] - elbow[0]) * t, elbow[1] + (hand[1] - elbow[1]) * t)
                dx, dy = hand[0] - elbow[0], hand[1] - elbow[1]
                n = math.hypot(dx, dy) or 1.0
                w = b.fore_w * 0.42
                paint.line((c[0] - dy / n * w, c[1] + dx / n * w),
                           (c[0] + dy / n * w + dx / n * 1.5, c[1] - dx / n * w + dy / n * 1.5),
                           0.7, shade(look.glove, 0.7 * k))
        if "sleeves" in look.extras:    # wide hanging miko sleeve
            dx, dy = elbow[0] - shoulder[0], elbow[1] - shoulder[1]
            sleeve = [shoulder, (elbow[0] + dx * 0.15, elbow[1] + dy * 0.15),
                      (elbow[0] + dx * 0.1, elbow[1] + b.upper_arm * 0.75),
                      (shoulder[0] + dx * 0.2, shoulder[1] + b.upper_arm * 0.55)]
            paint.poly_shaded(sleeve, shade(look.outfit, k))
            paint.line(sleeve[1], sleeve[2], 1.4, shade(look.accent, k))
        fist = look.skin if look.bare_arms or "wraps" not in look.extras and \
            look.glove == look.outfit else look.glove
        self._draw_fist(elbow, hand, shade(fist, k), facing)
        if front and "katana" in look.extras and self._blade_drawn:
            self._draw_blade(elbow, hand)

    def _draw_fist(self, elbow: Point, hand: Point, color: Color, facing: int) -> None:
        """Clenched fist with knuckles and thumb, aligned with the forearm."""
        size = self.body.fore_w * 0.78
        outline, knuckles, thumb = anatomy.fist_points(elbow, hand, size, facing)
        paint = self.paint
        paint.poly_shaded(outline, color, depth=0.8)
        crease = shade(color, 0.62)
        for a, b2 in zip(knuckles, knuckles[1:], strict=False):
            paint.line(a, b2, 0.45, crease)
        for kx, ky in knuckles:
            paint.line((kx, ky), (kx - (knuckles[0][0] - hand[0]) * 0.35,
                                  ky - (knuckles[0][1] - hand[1]) * 0.35), 0.35, crease)
        paint.limb(thumb[0], thumb[1], size * 0.3, size * 0.24, color)

    def _draw_foot(self, knee: Point, ankle: Point, facing: int, k: float) -> None:
        """Shoe / tabi with heel, instep and toes."""
        look = self.look
        size = self.body.shin * 0.23
        outline, sole = anatomy.foot_points(knee, ankle, size, facing)
        shoe = shade(look.shoe, k)
        self.paint.poly_shaded(outline, shoe, depth=0.82)
        self.paint.polygon(sole, shade(shoe, 0.55), outline=False)
        if look.head_style in ("ninja", "hood", "miko", "topknot"):   # split-toe tabi
            fx, fy = outline[3]
            self.paint.line((fx, fy), (fx - facing * size * 0.05, fy + size * 0.22), 0.45,
                            shade(shoe, 0.6))

    def _draw_blade(self, elbow: Point, hand: Point) -> None:
        """Katana held in the front hand (during the special)."""
        dx, dy = hand[0] - elbow[0], hand[1] - elbow[1]
        n = math.hypot(dx, dy) or 1.0
        ux, uy = dx / n, dy / n
        length = self.stats.height * 0.62
        tip = (hand[0] + ux * length, hand[1] + uy * length)
        paint = self.paint
        paint.limb(hand, tip, 3.2, 1.0, (200, 208, 222), shaded=False)
        paint.line((hand[0] + ux * 3, hand[1] + uy * 3), tip, 0.9, (255, 255, 255))
        paint.ellipse(hand, 1.4, 3.4, (230, 180, 60), angle=math.degrees(math.atan2(uy, ux)),
                      outline=True)

    def _torso_points(self, j: Joints) -> tuple[list[Point], dict[str, Point]]:
        b = self.body
        hx, hy = j.hip
        nx, ny = j.neck
        length = math.hypot(nx - hx, ny - hy) or 1.0
        dx, dy = (nx - hx) / length, (ny - hy) / length
        px, py = -dy, dx

        def at(t: float, side: float) -> Point:
            return hx + dx * length * t + px * side, hy + dy * length * t + py * side

        hw, sw = b.hip_w / 2, b.torso_w / 2
        # hips -> waist -> ribs -> chest -> shoulders -> trapezius (one side each)
        side = [(0.0, hw), (0.2, hw * 0.88), (0.45, sw * 0.86), (0.7, sw * 1.02),
                (0.88, sw * 1.04), (0.97, sw * 0.86), (1.0, sw * 0.5)]
        pts = [at(t, w) for t, w in side] + [at(t, -w) for t, w in reversed(side)]
        anchors = {"waist": at(0.14, 0), "chest": at(0.65, 0), "neck": at(1.0, 0),
                   "dir": (dx, dy), "perp": (px, py), "len": (length, 0.0)}
        return pts, anchors

    def _draw_torso(self, j: Joints, facing: int) -> None:
        look, b, paint = self.look, self.body, self.paint
        pts, a = self._torso_points(j)
        px, py = a["perp"]
        hw = b.hip_w / 2
        paint.poly_shaded(pts, look.outfit, depth=0.78)

        covered = {"armor", "scales"} & set(look.extras) or look.head_style in ("ninja", "hood")
        if not covered:
            self._draw_collar(a, facing)

        self._draw_folds(a, facing)
        # Belt / obi: a flat band around the waist with a knot at the front
        wx, wy = a["waist"]
        dx, dy = a["dir"]
        belt_w = b.limb_w * (0.75 if "hakama" in look.extras else 0.5)
        half = belt_w / 2
        bw = hw * 1.02
        band = [(wx + px * bw - dx * half, wy + py * bw - dy * half),
                (wx + px * bw + dx * half, wy + py * bw + dy * half),
                (wx - px * bw + dx * half, wy - py * bw + dy * half),
                (wx - px * bw - dx * half, wy - py * bw - dy * half)]
        paint.poly_shaded(band, look.accent, depth=0.85)
        fx, fy = px * facing, py * facing
        knot = (wx + fx * hw * 0.55, wy + fy * hw * 0.55)
        for lean in (-0.18, 0.22):
            tail = (knot[0] - dx * belt_w * 2.2 + fx * belt_w * lean * 3,
                    knot[1] - dy * belt_w * 2.2 + fy * belt_w * lean * 3)
            paint.limb(knot, tail, belt_w * 0.55, belt_w * 0.4, shade(look.accent, 0.9))
        paint.ellipse(knot, belt_w * 0.42, belt_w * 0.5, shade(look.accent, 0.95),
                      outline=True)
        if "katana" in look.extras and not self._blade_drawn:
            self._draw_sheath(j, facing)
        self._draw_torso_extras(j, a, facing)

    def _draw_folds(self, a: dict[str, Point], facing: int) -> None:
        """A few soft fabric creases on the jacket (or muscle lines on bare skin)."""
        look, paint = self.look, self.paint
        if {"armor", "scales"} & set(look.extras):
            return
        dx, dy = a["dir"]
        px, py = a["perp"][0] * facing, a["perp"][1] * facing
        length = a["len"][0]
        sw = self.body.torso_w / 2
        nx, ny = a["neck"]
        crease = shade(look.outfit, 0.78)
        for side, t0, t1 in ((-0.55, 0.85, 0.45), (0.15, 0.6, 0.3)):
            paint.line((nx - dx * length * (1 - t0) + px * sw * side,
                        ny - dy * length * (1 - t0) + py * sw * side),
                       (nx - dx * length * (1 - t1) + px * sw * (side + 0.25),
                        ny - dy * length * (1 - t1) + py * sw * (side + 0.25)), 0.55, crease)

    def _draw_collar(self, a: dict[str, Point], facing: int) -> None:
        """Open gi collar: skin triangle at the front plus lapel lines."""
        look, paint = self.look, self.paint
        dx, dy = a["dir"]
        fx, fy = a["perp"][0] * facing, a["perp"][1] * facing
        length = a["len"][0]
        sw = self.body.torso_w / 2
        nx, ny = a["neck"]
        cx, cy = a["chest"]
        deep = 0.45 if "vest" in look.extras else 0.22
        v_bottom = (nx - dx * length * deep + fx * sw * 0.55,
                    ny - dy * length * deep + fy * sw * 0.55)
        collar = [(nx + fx * sw * 0.46, ny + fy * sw * 0.46),
                  (nx - fx * sw * 0.12, ny - fy * sw * 0.12), v_bottom]
        paint.polygon(collar, look.skin, outline=False)
        paint.polygon([collar[1], (collar[1][0] - dx * 2, collar[1][1] - dy * 2), v_bottom],
                      shade(look.skin, 0.78), outline=False)
        lapel = shade(look.outfit, 0.6) if "vest" not in look.extras else look.accent
        paint.line(collar[1], v_bottom, 1.3, lapel)
        paint.line(collar[0], v_bottom, 1.0, lapel)
        if "vest" in look.extras:   # visible abs on the open chest
            paint.line((cx + fx * sw * 0.55, cy + fy * sw * 0.55),
                       (cx + fx * sw * 0.55 - dx * 4, cy + fy * sw * 0.55 - dy * 4), 0.8,
                       shade(look.skin, 0.7))

    def _draw_torso_extras(self, j: Joints, a: dict[str, Point], facing: int) -> None:
        look, b, paint = self.look, self.body, self.paint
        dx, dy = a["dir"]
        px, py = a["perp"]
        length = a["len"][0]
        hw, sw = b.hip_w / 2, b.torso_w / 2
        nx, ny = a["neck"]
        if "armor" in look.extras:
            for t in (0.38, 0.56, 0.74):
                c = (j.hip[0] + dx * length * t, j.hip[1] + dy * length * t)
                paint.line((c[0] + px * sw * 0.95, c[1] + py * sw * 0.95),
                           (c[0] - px * sw * 0.95, c[1] - py * sw * 0.95), 1.3,
                           shade(look.outfit, 0.58))
        if "scales" in look.extras:
            k = self.ss
            for t in (0.3, 0.5, 0.7):
                for s in (-0.5, 0.0, 0.5):
                    c = (j.hip[0] + dx * length * t + px * sw * s,
                         j.hip[1] + dy * length * t + py * sw * s)
                    pc = paint.p(c)
                    pygame.draw.arc(self.canvas, shade(look.accent, 0.75),
                                    (pc[0] - 4 * k, pc[1] - 3 * k, 8 * k, 6 * k),
                                    math.pi, 2 * math.pi, max(1, round(k)))
        if "sash" in look.extras and look.head_style == "monk":
            paint.limb((nx - px * sw * 0.7, ny - py * sw * 0.7),
                       (j.hip[0] + px * hw * 0.9, j.hip[1] + py * hw * 0.9), 4.0, 4.0, look.accent)

    def _draw_sheath(self, j: Joints, facing: int) -> None:
        """Sheathed katana stuck in the belt, handle pointing forward."""
        h = self.stats.height
        hx, hy = j.hip
        back = (hx - facing * h * 0.36, hy + h * 0.04)
        front = (hx + facing * h * 0.1, hy - h * 0.1)
        handle = (hx + facing * h * 0.26, hy - h * 0.17)
        self.paint.limb(back, front, 2.8, 3.4, (30, 26, 34))
        self.paint.limb(front, handle, 3.0, 2.8, (230, 226, 220), shaded=False)
        for t in (0.3, 0.6):
            c = (front[0] + (handle[0] - front[0]) * t, front[1] + (handle[1] - front[1]) * t)
            self.paint.circle(c, 0.9, (40, 34, 50), outline=False)
        self.paint.ellipse(front, 1.2, 3.0, (220, 170, 60), outline=True,
                           angle=math.degrees(math.atan2(handle[1] - front[1],
                                                         handle[0] - front[0])))

    def _draw_neck(self, j: Joints) -> None:
        b = self.body
        top = (j.neck[0] + (j.head[0] - j.neck[0]) * 0.55,
               j.neck[1] + (j.head[1] - j.neck[1]) * 0.55)
        self.paint.limb((j.neck[0], j.neck[1] + 1), top, b.head_r * 0.95, b.head_r * 0.78,
                        shade(self.look.skin, 0.86), shaded=True)

    def _draw_head(self, j: Joints, facing: int, time: float) -> None:
        Head(self.paint, self.look, j.head, self.body.head_r, facing, time).draw()

    def _draw_behind(self, j: Joints, f: Fighter, facing: int, time: float) -> None:
        """Parts behind the body: scarf, hair, cape, ribbons, sash tails."""
        look, b = self.look, self.body
        speed = min(1.0, abs(f.vx) / 400)
        h = self.stats.height
        r = b.head_r
        if "scarf" in look.extras:
            anchor = (j.neck[0] - facing * r * 0.4, j.neck[1] + 2)
            self._chain(anchor, 6, h * 0.075, 62 + 25 * speed, facing, time, 14, 9,
                        b.fore_w * 1.0, b.fore_w * 0.5, look.accent)
        if look.head_style in ("long_hair", "miko"):
            anchor = (j.head[0] - facing * r * 0.55, j.head[1] - r * 0.1)
            self._chain(anchor, 6, h * 0.075, 16 + 30 * speed, facing, time, 6, 3,
                        r * 1.7, r * 0.5, look.hair)
            if look.head_style == "miko":   # white paper tie (takenaga)
                tie = (j.head[0] - facing * r * 1.0, j.head[1] + r * 1.2)
                self.paint.limb(tie, (tie[0] - facing * r * 0.3, tie[1] + r * 0.7),
                                r * 0.45, r * 0.35, (250, 250, 250))
        if look.head_style == "ponytail":
            anchor = (j.head[0] - facing * r * 0.7, j.head[1] - r * 0.75)
            self._chain(anchor, 6, h * 0.055, 32 + 30 * speed, facing, time, 14, 6,
                        r * 0.75, r * 0.08, look.hair)
        if "cape" in look.extras:
            anchor = (j.neck[0] - facing * b.torso_w * 0.3, j.neck[1] + 3)
            self._chain(anchor, 4, h * 0.11, 12 + 35 * speed, facing, time, 6, 3,
                        b.torso_w * 0.75, b.torso_w * 0.95, shade(look.outfit, 0.8))
        if "ribbons" in look.extras:
            anchor = (j.hip[0] - facing * b.hip_w * 0.4, j.hip[1] - 4)
            for k in (0, 1):
                self._chain(anchor, 5, h * 0.06, 40 + 30 * speed + k * 15, facing, time,
                            16, 7, 3.2, 1.4, look.accent, phase=k * 1.7)
        if "sash" in look.extras:
            anchor = (j.hip[0] - facing * b.hip_w * 0.45, j.hip[1] - 6)
            for k in (0, 1):
                self._chain(anchor, 3, h * 0.07, 20 + k * 18 + 30 * speed, facing, time,
                            10, 5, 4.0, 2.4, look.accent, phase=k)
        if "hakama" in look.extras:     # bow of the belt at the back
            anchor = (j.hip[0] - facing * b.hip_w * 0.5, j.hip[1] - h * 0.04)
            for k in (0, 1):
                self._chain(anchor, 2, h * 0.06, 30 + k * 30 + 20 * speed, facing, time,
                            8, 4, 3.6, 2.2, look.accent, phase=k)

    def _draw_front_extras(self, j: Joints, front: bool) -> None:
        look, b = self.look, self.body
        if "pauldrons" in look.extras:
            shoulder = j.shoulder_f if front else j.shoulder_b
            elbow = j.elbow_f if front else j.elbow_b
            color = look.hair if front else shade(look.hair, BACK_SHADE)
            # two overlapping armour plates (sode) hanging from the shoulder
            ux, uy = elbow[0] - shoulder[0], elbow[1] - shoulder[1]
            n = math.hypot(ux, uy) or 1.0
            ux, uy = ux / n, uy / n
            px, py = -uy, ux
            w = b.limb_w * 0.72
            sx, sy = shoulder

            def at(along: float, side: float) -> Point:
                return sx + ux * along + px * side, sy + uy * along + py * side

            for k, (t0, t1) in enumerate(((-0.12, 0.3), (0.12, 0.48))):
                top, low = b.upper_arm * t0, b.upper_arm * t1
                plate = [at(top, w * 0.9), at(low, w), at(low, -w), at(top, -w * 0.9)]
                self.paint.poly_shaded(plate, shade(color, 1.0 - k * 0.08), depth=0.8)
                self.paint.line(plate[1], plate[2], 0.8, look.accent)

    def _draw_beads(self, j: Joints) -> None:
        if "beads" not in self.look.extras:
            return
        b = self.body
        nx, ny = j.neck
        for i in range(7):
            a = math.pi * (0.15 + 0.7 * i / 6)
            p = (nx + math.cos(a) * b.torso_w * 0.42, ny + 4 + math.sin(a) * b.head_r * 0.9)
            self.paint.circle(p, 2.4, self.look.accent, shaded=True)

    # ================================================================ public
    def render(self, f: Fighter, crop: bool = True
               ) -> tuple[pygame.Surface, Joints, tuple[int, int]]:
        """Render the fighter.

        Returns the image (output pixels), the joints relative to the feet
        and the logical canvas position of the image's top-left corner. With
        ``crop`` only the area around the body is scaled down (faster).
        """
        from src.game.fighter import FighterState

        self._update_motion(f)
        pose = self._smoothed_pose(f)
        facing = -f.facing if self._turned_away(f) else f.facing
        joints = solve(pose, self.body, facing)
        if self._flipping(f):
            jp = self.stats.jump_power
            progress = max(0.0, min(1.0, (f.vy + jp) / (2 * jp)))
            forward = 1 if f.vx * f.facing > 0 else -1
            pivot = ((joints.hip[0] + joints.neck[0]) / 2, (joints.hip[1] + joints.neck[1]) / 2)
            joints = rotate(joints, pivot, 360 * _ease(progress) * f.facing * forward)
        elif self._squash and f.state != FighterState.KO and not f.knocked_down:
            sx, sy = 1 + 0.07 * self._squash, 1 - 0.11 * self._squash
            joints = joints.transformed(lambda p: (p[0] * sx, p[1] * sy))
        # K.O. and knockdown: tip over backwards; getting up rotates back upright.
        if f.state == FighterState.KO or (f.knocked_down and not f.getting_up):
            self.ko_angle = min(90.0, self.ko_angle + 6.0)
        elif f.knocked_down:
            self.ko_angle = min(self.ko_angle, 90.0 * _ease(f.stun_frames / GETUP_FRAMES))
        else:
            self.ko_angle = 0.0
        if self.ko_angle > 0:
            joints = rotate(joints, (0.0, 0.0), -self.ko_angle * f.facing)
            lowest = max(p[1] for p in joints.points().values())
            joints = joints.transformed(lambda p: (p[0], p[1] - lowest))

        if crop:
            margin = self.stats.height * CROP_MARGIN
            xs = [self.origin[0] + p[0] for p in joints.points().values()]
            ys = [self.origin[1] + p[1] for p in joints.points().values()]
            left = max(0, math.floor(min(xs) - margin))
            top = max(0, math.floor(min(ys) - margin))
            right = min(self.cw, math.ceil(max(xs) + margin))
            bottom = min(self.ch, math.ceil(max(ys) + margin * 0.3))
        else:
            left, top, right, bottom = 0, 0, self.cw, self.ch
        area = pygame.Rect(round(left * self.ss), round(top * self.ss),
                           round((right - left) * self.ss), round((bottom - top) * self.ss))
        area = area.clip(self.canvas.get_rect())
        # Only the visible area is cleared and drawn (everything else is clipped).
        self.canvas.set_clip(area)
        self.canvas.fill((0, 0, 0, 0))
        time = f.anim_time
        self.paint.set_facing(facing)
        self._blade_drawn = (f.attack is not None and f.attack.kind == AttackType.SPECIAL
                             and attack_progress(f)[0] != "startup")
        self._draw_behind(joints, f, facing, time)
        self._draw_arm(joints, front=False)
        self._draw_front_extras(joints, front=False)
        self._draw_leg(joints, front=False, facing=facing)
        self._draw_leg(joints, front=True, facing=facing)
        self._draw_torso(joints, facing)
        self._draw_beads(joints)
        self._draw_neck(joints)
        self._draw_head(joints, facing, time)
        self._draw_arm(joints, front=True)
        self._draw_front_extras(joints, front=True)

        self.canvas.set_clip(None)
        out = (max(1, round((right - left) * self.out_scale)),
               max(1, round((bottom - top) * self.out_scale)))
        image = pygame.transform.smoothscale(self.canvas.subsurface(area), out)
        return image, joints, (left, top)

    def to_world(self, f: Fighter, p: Point) -> Point:
        return f.x + p[0] * self.zoom, f.y + p[1] * self.zoom

    def draw(self, f: Fighter, surface: pygame.Surface) -> None:
        """Draw shadow, afterimages, the fighter and its special effects."""
        self._frame += 1
        image, joints, offset = self.render(f)
        self.joints_world = joints.transformed(lambda p: self.to_world(f, p))
        topleft = self.image_position(f, offset)

        self.draw_shadow(f, surface)
        self._draw_dust(surface)
        self._update_afterimages(f, image, topleft, surface)

        if f.hit_flash > 0:
            image = image.copy()
            image.fill((110, 110, 110), special_flags=pygame.BLEND_RGB_ADD)
        gfx.blit(surface, image, topleft)
        self._draw_special_fx(f, surface)

    def draw_silhouette(self, f: Fighter, surface: pygame.Surface,
                        color: Color = (34, 26, 48)) -> None:
        """Draw only the dark outline shape of the fighter (unknown opponent)."""
        image, _, offset = self.render(f)
        image = image.copy()
        image.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
        image.fill((*color, 0), special_flags=pygame.BLEND_RGBA_ADD)
        gfx.blit(surface, image, self.image_position(f, offset))

    def image_position(self, f: Fighter, offset: tuple[int, int]) -> tuple[float, float]:
        """Screen position of a rendered image's top-left corner."""
        return (f.x + (offset[0] - self.origin[0]) * self.zoom,
                f.y + (offset[1] - self.origin[1]) * self.zoom)

    def draw_shadow(self, f: Fighter, surface: pygame.Surface) -> None:
        air = max(0.0, settings.GROUND_Y - f.y)
        width = max(24, int(self.stats.width * 1.6 * self.zoom - air * 0.18))
        lying = (f.is_ko or (f.knocked_down and not f.getting_up)) and f.on_ground
        if lying:
            width = int(self.stats.height * 1.1)
        shadow = gfx.surface((width, 14), alpha=True)
        gfx.ellipse(shadow, (0, 0, 0, 120), (0, 0, width, 14))
        # A knocked-out fighter lies backwards (away from where it faced).
        center = f.x - f.facing * self.stats.height * 0.45 if lying else f.x
        gfx.blit(surface, shadow, (center - width / 2, settings.GROUND_Y - 6))

    def _draw_dust(self, surface: pygame.Surface) -> None:
        for puff in list(self.dust):
            puff.age += 1 / 60
            if puff.age >= DUST_LIFE:
                self.dust.remove(puff)
                continue
            t = puff.age / DUST_LIFE
            x = puff.x + puff.direction * 46 * (1 - (1 - t) ** 2)
            effects.glow(surface, (x, puff.y - 8 * t), 8 + 16 * t, (200, 190, 200),
                         int(130 * (1 - t)))

    def _update_afterimages(self, f: Fighter, image: pygame.Surface,
                            topleft: tuple[float, float], surface: pygame.Surface) -> None:
        dashing = (f.attack is not None and f.attack.kind == AttackType.SPECIAL
                   and self.look.special_fx == "afterimage" and abs(f.vx) > 100)
        if dashing and self._frame % 2 == 0:
            silhouette = image.copy()
            silhouette.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
            silhouette.fill((*self.look.fx_color, 0), special_flags=pygame.BLEND_RGBA_ADD)
            self.afterimages.append(_Afterimage(silhouette, topleft, self.AFTERIMAGE_LIFE))
        for ghost in list(self.afterimages):
            ghost.life -= 1
            if ghost.life <= 0:
                self.afterimages.remove(ghost)
                continue
            ghost.image.set_alpha(int(150 * ghost.life / self.AFTERIMAGE_LIFE))
            gfx.blit(surface, ghost.image, ghost.pos)
        if dashing:
            center = self.to_world(f, (0.0, -self.stats.height * 0.5))
            effects.draw_speed_lines(surface, center, f.facing, shade(self.look.fx_color, 1.3))

    def _draw_special_fx(self, f: Fighter, surface: pygame.Surface) -> None:
        attack = f.attack
        joints = self.joints_world
        fx = self.look.special_fx
        point, width, color = None, 14, self.look.fx_color
        if attack is not None and joints is not None:
            if attack.kind == AttackType.SPECIAL and fx in ("crescent", "wind"):
                point = joints.foot_f
            elif attack.kind in SMEAR_WIDTH:
                phase, p = attack_progress(f)
                if phase == "active" or (phase == "recovery" and p < 0.2):
                    point = (joints.foot_f if attack.kind == AttackType.KICK
                             else joints.hand_b if attack.move == "cross" else joints.hand_f)
                    width, color = SMEAR_WIDTH[attack.kind], shade(self.look.accent, 1.5)
        if point is not None:
            self.trail.append(point)
            effects.draw_trail(surface, list(self.trail), color, width)
        else:
            self.trail.clear()
        if attack is None or attack.kind != AttackType.SPECIAL or joints is None:
            return
        phase, p = attack_progress(f)
        if fx == "lightning" and phase == "active":
            effects.draw_lightning(surface, f.attack_rect(attack), self.look.fx_color)
        elif fx == "serpent" and phase in ("active", "recovery"):
            reach_end = f.attack_rect(attack)
            end = (reach_end.right if f.facing > 0 else reach_end.left, reach_end.centery)
            progress = 1.0 if phase == "active" else max(0.0, 1.0 - p * 1.6)
            if progress > 0:
                effects.draw_serpent(surface, joints.hand_f, end, self.look.fx_color,
                                     f.anim_time, progress)
        elif fx == "wind" and phase == "active":
            center = self.to_world(f, (0.0, -self.stats.height * 0.5))
            effects.draw_whirl(surface, center, self.stats.height * 0.55, self.look.fx_color,
                               f.anim_time)
        elif fx == "slash" and (phase == "active" or (phase == "recovery" and p < 0.35)):
            area = f.attack_rect(attack)
            fade = 1.0 if phase == "active" else 1.0 - p / 0.35
            effects.draw_slash(surface, area, f.facing, self.look.fx_color, fade)
        elif fx in ("ice", "quake", "lightning", "fire", "talisman") and phase == "startup":
            effects.glow(surface, joints.hand_f, 10 + 16 * p, self.look.fx_color, 70)


# --- helpers for menus ----------------------------------------------------------------
_portrait_cache: dict[tuple[str, int, int, float, float, float], pygame.Surface] = {}


def render_portrait(stats: CharacterStats, size: tuple[int, int],
                    make_fighter: Callable[[CharacterStats], Fighter],
                    crop_height: float = 0.62, center_dy: float = 0.32) -> pygame.Surface:
    """Head-and-shoulders picture of a character (pixel surface, cached).

    ``size`` is logical; the result has ``size * gfx.SCALE`` pixels.
    """
    key = (stats.name, size[0], size[1], gfx.SCALE, crop_height, center_dy)
    if key not in _portrait_cache:
        fighter = make_fighter(stats)
        renderer = FighterRenderer(stats)
        image, joints, _ = renderer.render(fighter, crop=False)
        head = joints.head
        cx = renderer.origin[0] + head[0]
        cy = renderer.origin[1] + head[1]
        crop_h = stats.height * crop_height
        crop_w = crop_h * size[0] / size[1]
        rect = pygame.Rect(0, 0, crop_w, crop_h)
        rect.center = (int(cx - fighter.facing * stats.height * 0.04),
                       int(cy + crop_h * center_dy))
        area = gfx.rect_px(rect).clip(image.get_rect())
        _portrait_cache[key] = pygame.transform.smoothscale(
            image.subsurface(area), (gfx.px(size[0]), gfx.px(size[1])))
    return _portrait_cache[key]
