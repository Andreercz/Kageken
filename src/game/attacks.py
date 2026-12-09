"""Attack definitions (frame data, damage, hitbox geometry).

All timings are in logic frames (the game updates at a fixed 60 Hz).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

GETUP_FRAMES = 18   # last frames of a knockdown, in which the fighter stands up again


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
        knockdown: A clean hit throws the defender to the floor; while lying
            and getting up the defender cannot be hit.
        move: Animation key for attacks with their own pose (combo moves,
            sweep, flying kick). Empty: the pose of ``kind`` is used.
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
    knockdown: bool = False
    move: str = ""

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

# --- Variants: crouching / jumping kick ----------------------------------------------
SWEEP = AttackData(
    name="Feger", kind=AttackType.KICK, damage=8, startup=8, active=4,
    recovery=20, reach=84, hit_y=0.88, hit_height=24, hitstun=40,
    blockstun=10, knockback=160, knockdown=True, move="sweep",
)

AIR_KICK = AttackData(
    name="Flugtritt", kind=AttackType.KICK, damage=9, startup=4, active=9,
    recovery=6, reach=58, hit_y=0.72, hit_height=34, hitstun=18,
    blockstun=10, knockback=240, move="air_kick",
)

# --- Combo follow-ups (only reachable by chaining) ------------------------------------
CROSS = AttackData(
    name="Gerade", kind=AttackType.LIGHT, damage=6, startup=4, active=3,
    recovery=9, reach=60, hit_y=0.28, hit_height=24, hitstun=16,
    blockstun=9, knockback=170, lunge=110, move="cross",
)

UPPERCUT = AttackData(
    name="Aufwärtshaken", kind=AttackType.HEAVY, damage=10, startup=6, active=4,
    recovery=20, reach=60, hit_y=0.22, hit_height=44, hitstun=40,
    blockstun=12, knockback=240, lunge=150, knockdown=True, move="uppercut",
)

SPIN_KICK = AttackData(
    name="Drehtritt", kind=AttackType.KICK, damage=11, startup=9, active=5,
    recovery=20, reach=84, hit_y=0.32, hit_height=30, hitstun=40,
    blockstun=12, knockback=400, lunge=150, knockdown=True, move="spin_kick",
)

BASIC_ATTACKS: dict[AttackType, AttackData] = {
    AttackType.LIGHT: LIGHT_PUNCH,
    AttackType.HEAVY: HEAVY_PUNCH,
    AttackType.KICK: KICK,
}


# --- Combos ----------------------------------------------------------------------------
# If an attack connects (hit or block), pressing the right button during it
# cancels the rest of the attack into the follow-up: (current attack, button).
COMBO_ROUTES: dict[tuple[AttackData, AttackType], AttackData] = {
    (LIGHT_PUNCH, AttackType.LIGHT): CROSS,
    (LIGHT_PUNCH, AttackType.HEAVY): HEAVY_PUNCH,
    (LIGHT_PUNCH, AttackType.KICK): KICK,
    (CROSS, AttackType.LIGHT): UPPERCUT,
    (CROSS, AttackType.KICK): SPIN_KICK,
    (CROSS, AttackType.HEAVY): HEAVY_PUNCH,
    (KICK, AttackType.KICK): SPIN_KICK,
    (KICK, AttackType.HEAVY): HEAVY_PUNCH,
}


@dataclass(frozen=True)
class ComboInfo:
    """A named combo for the help screen and the README."""

    name: str
    buttons: tuple[AttackType, ...]
    description: str


COMBO_LIST: tuple[ComboInfo, ...] = (
    ComboInfo("Drei-Schlag", (AttackType.LIGHT,) * 3,
              "Jab, Gerade, Aufwärtshaken - wirft zu Boden"),
    ComboInfo("Wirbelsturm", (AttackType.LIGHT, AttackType.LIGHT, AttackType.KICK),
              "Jab, Gerade, Drehtritt - wirft weit zu Boden"),
    ComboInfo("Doppeltritt", (AttackType.KICK, AttackType.KICK),
              "Tritt, Drehtritt - wirft zu Boden"),
    ComboInfo("Hammer", (AttackType.LIGHT, AttackType.HEAVY),
              "Jab, dann sofort der schwere Schlag"),
    ComboInfo("Spezial-Abbruch", (AttackType.LIGHT, AttackType.SPECIAL),
              "Jeder Treffer kann in den Spezialangriff abgebrochen werden"),
)


def combo_follow_up(current: AttackData, button: AttackType,
                    special: AttackData) -> AttackData | None:
    """The attack ``button`` chains into after ``current``, or ``None``."""
    if current.kind == AttackType.SPECIAL:
        return None
    if button == AttackType.SPECIAL:
        return special
    return COMBO_ROUTES.get((current, button))
