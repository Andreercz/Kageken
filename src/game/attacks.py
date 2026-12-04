"""Attack definitions (frame data, damage, hitbox geometry).

All timings are in logic frames (the game updates at a fixed 60 Hz).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AttackType(str, Enum):
    """The four attack buttons every fighter has."""

    LIGHT = "light"
    HEAVY = "heavy"
    KICK = "kick"
    SPECIAL = "special"


@dataclass(frozen=True)
class ProjectileData:
    """A projectile spawned by an attack on its first active frame."""

    speed: float        # px / s
    width: int
    height: int
    lifetime: float     # seconds before it fades out


@dataclass(frozen=True)
class AttackData:
    """Static description of one attack.

    Attributes:
        name: Display name.
        kind: Which button triggers it.
        damage: Base damage before character multiplier and blocking.
        startup: Frames before the hitbox appears.
        active: Frames the hitbox is active.
        recovery: Frames after the hitbox until the fighter can act again.
        reach: How far the hitbox extends beyond the body edge (px).
        hit_y: Vertical centre of the hitbox as fraction of body height,
            measured from the top (0 = head, 1 = feet).
        hit_height: Height of the hitbox in px.
        hitstun: Frames the defender cannot act after being hit.
        blockstun: Frames the defender is stuck in block after blocking.
        knockback: Horizontal push speed applied to the defender (px/s).
        lunge: Forward speed of the attacker during startup/active (px/s).
        cooldown: Seconds before the attack can be used again (specials).
        rise: Upward speed given to the attacker when the hitbox appears
            (anti-air attacks such as uppercuts), px/s.
        projectile: If set, the attack fires a projectile instead of using a
            melee hitbox.
        description: Short German text for the character select screen.
    """

    name: str
    kind: AttackType
    damage: float
    startup: int
    active: int
    recovery: int
    reach: int
    hit_y: float
    hit_height: int
    hitstun: int
    blockstun: int
    knockback: float
    lunge: float = 0.0
    cooldown: float = 0.0
    rise: float = 0.0
    projectile: ProjectileData | None = None
    description: str = ""

    @property
    def total_frames(self) -> int:
        """Full duration of the attack animation."""
        return self.startup + self.active + self.recovery


LIGHT_PUNCH = AttackData(
    name="Jab", kind=AttackType.LIGHT, damage=5, startup=4, active=3,
    recovery=7, reach=48, hit_y=0.28, hit_height=22, hitstun=14,
    blockstun=8, knockback=140,
)

HEAVY_PUNCH = AttackData(
    name="Strike", kind=AttackType.HEAVY, damage=12, startup=10, active=4,
    recovery=16, reach=66, hit_y=0.30, hit_height=28, hitstun=22,
    blockstun=14, knockback=340, lunge=120,
)

KICK = AttackData(
    name="Kick", kind=AttackType.KICK, damage=9, startup=7, active=4,
    recovery=12, reach=78, hit_y=0.62, hit_height=26, hitstun=18,
    blockstun=10, knockback=260,
)

DEFAULT_SPECIAL = AttackData(
    name="Schattensprint", kind=AttackType.SPECIAL, damage=15, startup=12,
    active=8, recovery=22, reach=70, hit_y=0.40, hit_height=56,
    hitstun=30, blockstun=18, knockback=560, lunge=520, cooldown=5.0,
    description="Blitzschneller Sprint mit Schlag",
)

BASIC_ATTACKS: dict[AttackType, AttackData] = {
    AttackType.LIGHT: LIGHT_PUNCH,
    AttackType.HEAVY: HEAVY_PUNCH,
    AttackType.KICK: KICK,
}
