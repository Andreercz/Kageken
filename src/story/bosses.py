"""Mini-bosses and bosses of the story mode - all defined in one place.

* **Mini-bosses** (levels 5, 10, 20, 25): bigger than normal fighters, more
  HP and damage and an own special attack.
* **Bosses** (levels 15 and 30): much stronger, with an own name and look,
  several attack patterns that they cycle through and a second phase
  ("enraged") below half health. Their health is shown as a big bar at
  the top of the screen.

Every boss gets its own :class:`~src.game.graphics.looks.Look`, registered
under the boss name, so the renderer draws it like any roster character.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from src.game.attacks import AttackData, AttackType, ProjectileData
from src.game.characters import HANA, KAGE, RAIKO, TETSU, YUKI, CharacterStats
from src.game.graphics.looks import LOOKS, Look
from src.game.settings import Difficulty
from src.game.wave_manager import EnemySpec, Side

MINIBOSS = "miniboss"
BOSS = "boss"


@dataclass(frozen=True)
class Pattern:
    """One attack pattern: a special attack and its visual effect style."""

    attack: AttackData
    fx: str


@dataclass(frozen=True)
class BossDef:
    """A (mini-)boss.

    Attributes:
        id: Key used in the level table (``src/story/levels.py``).
        name: Name shown on the health bar and in the wave banner.
        rank: ``miniboss`` or ``boss``.
        base: Roster character that provides the body proportions.
        look: Own appearance.
        max_hp: Health (a normal fighter has about 100).
        damage: Damage multiplier.
        size: Body scale (1.0 = normal fighter).
        speed: Walk speed multiplier.
        patterns: Special attacks - a boss cycles through all of them.
        enrage_at: HP ratio below which the boss enters phase 2 (bosses only).
        side: Screen edge the boss enters from.
        ai: AI difficulty of the boss.
    """

    id: str
    name: str
    rank: str
    base: CharacterStats
    look: Look
    max_hp: int
    damage: float
    size: float
    speed: float
    patterns: tuple[Pattern, ...]
    enrage_at: float = 0.0
    side: Side = Side.RIGHT
    ai: Difficulty = Difficulty.HARD

    @property
    def is_main_boss(self) -> bool:
        return self.rank == BOSS


# --- special attacks -------------------------------------------------------------------
def special(name: str, damage: float, **kw: object) -> AttackData:
    """Shorthand for a special attack with sensible defaults."""
    values: dict[str, object] = dict(
        startup=12, active=6, recovery=22, reach=70, hit_y=0.4, hit_height=60,
        hitstun=28, blockstun=16, knockback=420, cooldown=4.0,
    )
    values.update(kw)
    return AttackData(name=name, kind=AttackType.SPECIAL, damage=damage,
                      **values)  # type: ignore[arg-type]


EARTH_BREAKER = special(
    "Erdbrecher", 18, startup=18, active=1, recovery=26, reach=0, hit_y=0.85,
    hit_height=34, knockback=360, cooldown=4.0,
    projectile=ProjectileData(speed=300, width=64, height=34, lifetime=2.6),
    description="Riesige Bodenwelle")
FOX_FIRE = special(
    "Fuchsfeuer", 13, startup=8, active=1, recovery=14, reach=0, hit_y=0.3,
    hit_height=28, knockback=260, cooldown=2.2,
    projectile=ProjectileData(speed=560, width=30, height=28, lifetime=1.6),
    description="Schnelle Geisterflamme")
THUNDER_RUSH = special(
    "Donnersturm", 20, startup=14, active=10, recovery=24, reach=80, hit_height=80,
    lunge=640, knockback=600, cooldown=4.0, description="Blitz-Ansturm quer über die Arena")
BLIZZARD_SHARD = special(
    "Frostspeer", 15, startup=10, active=1, recovery=18, reach=0, hit_y=0.35,
    hit_height=24, hitstun=40, knockback=240, cooldown=2.8,
    projectile=ProjectileData(speed=620, width=46, height=20, lifetime=1.6),
    description="Eisspeer, der lange lähmt")
SHOGUN_CUT = special(
    "Shogun-Schnitt", 24, startup=15, active=4, recovery=24, reach=170, hit_height=70,
    lunge=300, knockback=520, cooldown=3.5, description="Gewaltiger Schwerthieb")
SHOGUN_QUAKE = special(
    "Stampfbeben", 18, startup=16, active=1, recovery=22, reach=0, hit_y=0.85,
    hit_height=36, knockback=380, cooldown=3.5,
    projectile=ProjectileData(speed=360, width=70, height=36, lifetime=2.2),
    description="Bodenwelle aus Stahl")
SHOGUN_CHARGE = special(
    "Stahlsturm", 20, startup=12, active=10, recovery=22, reach=60, hit_height=90,
    lunge=560, knockback=640, cooldown=3.5, description="Rammstoß in voller Rüstung")
SHADOW_DASH = special(
    "Schattenschritt", 20, startup=10, active=8, recovery=18, reach=70, hit_height=60,
    lunge=700, knockback=600, cooldown=3.0, description="Unsichtbar schneller Sprint")
SHADOW_ORB = special(
    "Seelenfeuer", 18, startup=12, active=1, recovery=18, reach=0, hit_y=0.35,
    hit_height=40, knockback=340, cooldown=3.0,
    projectile=ProjectileData(speed=500, width=48, height=44, lifetime=2.0),
    description="Violette Feuerkugel")
SHADOW_RISE = special(
    "Finstermond", 22, startup=5, active=12, recovery=20, reach=46, hit_y=0.15,
    hit_height=130, rise=900, knockback=360, cooldown=3.0,
    description="Aufsteigender Sicheltritt")


# --- the bosses ------------------------------------------------------------------------
BOSSES: dict[str, BossDef] = {b.id: b for b in (
    BossDef(
        "gorou", "Gorou der Brecher", MINIBOSS, TETSU,
        Look(outfit=(92, 70, 52), pants=(60, 46, 36), skin=(196, 140, 104),
             glove=(120, 120, 130), shoe=(40, 32, 28), accent=(230, 120, 40),
             hair=(70, 70, 80), eye=(240, 130, 40), bulk=1.3, head_style="helmet",
             extras=("armor", "pauldrons"), special_fx="quake", fx_color=(200, 130, 60)),
        max_hp=140, damage=0.9, size=1.2, speed=0.85, ai=Difficulty.EASY,
        patterns=(Pattern(EARTH_BREAKER, "quake"),), side=Side.RIGHT),
    BossDef(
        "kitsune", "Kitsune", MINIBOSS, HANA,
        Look(outfit=(236, 236, 244), pants=(200, 60, 70), skin=(246, 222, 206),
             glove=(246, 236, 236), shoe=(60, 30, 40), accent=(250, 140, 50),
             hair=(250, 170, 80), eye=(250, 190, 40), bulk=0.95, head_style="long_hair",
             extras=("ribbons", "sleeves"), special_fx="fire", fx_color=(90, 170, 255)),
        max_hp=140, damage=0.9, size=1.15, speed=1.1, ai=Difficulty.MEDIUM,
        patterns=(Pattern(FOX_FIRE, "fire"),), side=Side.LEFT),
    BossDef(
        "raijin", "Raijin-Wächter", MINIBOSS, RAIKO,
        Look(outfit=(40, 60, 120), pants=(30, 40, 80), skin=(170, 120, 90),
             glove=(250, 220, 90), shoe=(30, 30, 40), accent=(250, 230, 90),
             hair=(240, 240, 250), eye=(120, 220, 255), bare_arms=True, bulk=1.25,
             head_style="spiky", extras=("beads", "pauldrons"), special_fx="lightning",
             fx_color=(250, 230, 90)),
        max_hp=160, damage=0.95, size=1.22, speed=1.0, ai=Difficulty.MEDIUM,
        patterns=(Pattern(THUNDER_RUSH, "lightning"),), side=Side.RIGHT),
    BossDef(
        "yukionna", "Yuki-Onna", MINIBOSS, YUKI,
        Look(outfit=(220, 236, 250), pants=(170, 200, 236), skin=(236, 240, 250),
             glove=(200, 226, 250), shoe=(120, 150, 190), accent=(90, 160, 230),
             hair=(236, 244, 255), eye=(80, 180, 255), bulk=0.95, head_style="long_hair",
             extras=("sleeves", "hakama"), special_fx="ice", fx_color=(150, 220, 255)),
        max_hp=180, damage=1.0, size=1.18, speed=1.05, ai=Difficulty.MEDIUM,
        patterns=(Pattern(BLIZZARD_SHARD, "ice"),), side=Side.LEFT),
    BossDef(
        "shogun", "Der Eiserne Shogun", BOSS, TETSU,
        Look(outfit=(120, 24, 32), pants=(60, 20, 26), skin=(200, 150, 110),
             glove=(40, 40, 46), shoe=(30, 24, 26), accent=(240, 190, 60),
             hair=(40, 40, 46), eye=(255, 80, 60), bulk=1.4, arm_factor=1.05,
             head_style="helmet", extras=("armor", "pauldrons", "katana", "cape"),
             special_fx="slash", fx_color=(255, 200, 80)),
        max_hp=240, damage=0.9, size=1.32, speed=0.9, ai=Difficulty.MEDIUM,
        patterns=(Pattern(SHOGUN_CUT, "slash"), Pattern(SHOGUN_QUAKE, "quake"),
                  Pattern(SHOGUN_CHARGE, "afterimage")),
        enrage_at=0.5),
    BossDef(
        "kagemaru", "Kagemaru, Herr der Schatten", BOSS, KAGE,
        Look(outfit=(26, 18, 40), pants=(18, 12, 30), skin=(200, 190, 210),
             glove=(60, 30, 90), shoe=(14, 10, 20), accent=(170, 60, 255),
             hair=(20, 14, 30), eye=(200, 90, 255), bulk=1.15, arm_factor=1.08,
             head_style="hood", extras=("cape", "scarf", "pauldrons"),
             special_fx="afterimage", fx_color=(170, 80, 255)),
        max_hp=240, damage=0.9, size=1.36, speed=1.1, ai=Difficulty.MEDIUM,
        patterns=(Pattern(SHADOW_DASH, "afterimage"), Pattern(SHADOW_ORB, "fire"),
                  Pattern(SHADOW_RISE, "crescent")),
        enrage_at=0.5),
)}

ENRAGE_COOLDOWN = 0.6    # phase 2: specials recharge this much faster
ENRAGE_SPEED = 1.15      # phase 2: walk speed multiplier
ENRAGE_DAMAGE = 1.15     # phase 2: damage multiplier


def get_boss(boss_id: str) -> BossDef:
    if boss_id not in BOSSES:
        raise ValueError(f"unknown boss {boss_id!r}")
    return BOSSES[boss_id]


def variant_name(boss: BossDef, index: int) -> str:
    """Internal name of pattern ``index`` - each variant has its own look entry."""
    return boss.name if index == 0 else f"{boss.name}/{index}"


def boss_stats(boss: BossDef, pattern: int = 0, enraged: bool = False) -> CharacterStats:
    """Character stats of a boss using attack pattern ``pattern``."""
    attack = boss.patterns[pattern].attack
    speed, damage = boss.speed, boss.damage
    if enraged:
        attack = replace(attack, cooldown=round(attack.cooldown * ENRAGE_COOLDOWN, 2))
        speed *= ENRAGE_SPEED
        damage *= ENRAGE_DAMAGE
    base = boss.base
    return replace(
        base, name=variant_name(boss, pattern), title=boss.name, max_hp=boss.max_hp,
        damage_mult=round(damage, 3), walk_speed=base.walk_speed * speed,
        body_color=boss.look.outfit, accent_color=boss.look.accent, special=attack,
        width=round(base.width * boss.size), height=round(base.height * boss.size))


def boss_spec(boss: BossDef) -> EnemySpec:
    """Enemy entry for the wave manager."""
    return EnemySpec(boss_stats(boss), boss.side, boss.ai, rank=boss.rank,
                     title=boss.name, brain=lambda: BossBrain(boss))


def _register_looks() -> None:
    """Make the renderer know every boss look (one entry per attack pattern)."""
    for boss in BOSSES.values():
        for i, pattern in enumerate(boss.patterns):
            LOOKS[variant_name(boss, i)] = replace(boss.look, special_fx=pattern.fx)


_register_looks()


class BossBrain:
    """Attack-pattern cycling and phase 2 of a boss during a fight.

    The scene calls :meth:`update` every frame with the boss' current
    special cooldown and HP ratio and applies the stats it returns.
    """

    def __init__(self, boss: BossDef) -> None:
        self.boss = boss
        self.pattern = 0
        self.enraged = False
        self._last_cooldown = 0.0
        self._switch_pending = False

    def update(self, special_cooldown: float, hp_ratio: float,
               busy: bool = False) -> tuple[CharacterStats | None, str]:
        """Return (new stats or None, event) - event is ``""``, ``pattern`` or ``enrage``.

        ``busy`` (the boss is mid-attack) delays a pattern switch until the
        attack has finished, so animation and effect always match.
        """
        if special_cooldown > self._last_cooldown + 1e-6 and len(self.boss.patterns) > 1:
            self._switch_pending = True             # the special was just used
        self._last_cooldown = special_cooldown
        event = ""
        if (self.boss.enrage_at > 0 and not self.enraged and 0 < hp_ratio
                and hp_ratio <= self.boss.enrage_at):
            self.enraged = True
            event = "enrage"
        if self._switch_pending and not busy:
            self._switch_pending = False
            self.pattern = (self.pattern + 1) % len(self.boss.patterns)
            event = event or "pattern"
        if not event:
            return None, ""
        return boss_stats(self.boss, self.pattern, self.enraged), event
