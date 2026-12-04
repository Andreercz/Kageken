"""Character roster: stats, colours and one special attack per character.

All characters are original creations for Kageken.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.game.attacks import (
    DEFAULT_SPECIAL,
    AttackData,
    AttackType,
    ProjectileData,
)

Color = tuple[int, int, int]


@dataclass(frozen=True)
class CharacterStats:
    """Static attributes of a playable character."""

    name: str
    title: str              # short German epithet shown in the select screen
    max_hp: int
    damage_mult: float      # multiplier applied to every attack
    walk_speed: float       # px / s
    jump_power: float       # initial upward velocity in px / s
    body_color: Color
    accent_color: Color
    special: AttackData = field(default=DEFAULT_SPECIAL)
    width: int = 56
    height: int = 120


# --- Special attacks -----------------------------------------------------------
SHADOW_RUSH = DEFAULT_SPECIAL

THUNDER_HAMMER = AttackData(
    name="Donnerhammer", kind=AttackType.SPECIAL, damage=26, startup=22,
    active=6, recovery=24, reach=96, hit_y=0.45, hit_height=110,
    hitstun=36, blockstun=22, knockback=620, cooldown=5.0,
    description="Langsamer, gewaltiger Hieb mit riesiger Trefferzone",
)

FROST_SHARD = AttackData(
    name="Frostsplitter", kind=AttackType.SPECIAL, damage=14, startup=10,
    active=1, recovery=18, reach=0, hit_y=0.30, hit_height=18,
    hitstun=22, blockstun=12, knockback=260, cooldown=2.5,
    projectile=ProjectileData(speed=620, width=34, height=18, lifetime=1.6),
    description="Schneller Eissplitter als Fernangriff (hoch)",
)

EARTH_WAVE = AttackData(
    name="Erdwelle", kind=AttackType.SPECIAL, damage=16, startup=16,
    active=1, recovery=22, reach=0, hit_y=0.86, hit_height=30,
    hitstun=28, blockstun=16, knockback=360, cooldown=4.5,
    projectile=ProjectileData(speed=380, width=46, height=30, lifetime=2.2),
    description="Langsame Bodenwelle - Ducken hilft nicht",
)

CRESCENT_RISE = AttackData(
    name="Mondsichel", kind=AttackType.SPECIAL, damage=17, startup=5,
    active=12, recovery=22, reach=40, hit_y=0.15, hit_height=120,
    hitstun=30, blockstun=16, knockback=300, cooldown=3.5, rise=880,
    description="Aufsteigender Tritt - stark gegen Springer",
)

VIPER_FANG = AttackData(
    name="Vipernbiss", kind=AttackType.SPECIAL, damage=14, startup=9,
    active=4, recovery=20, reach=190, hit_y=0.35, hit_height=20,
    hitstun=26, blockstun=14, knockback=420, cooldown=3.5,
    description="Extrem weiter Stoß aus sicherer Distanz",
)

FLAME_ORB = AttackData(
    name="Flammenkugel", kind=AttackType.SPECIAL, damage=15, startup=12,
    active=1, recovery=20, reach=0, hit_y=0.35, hit_height=34,
    hitstun=24, blockstun=14, knockback=320, cooldown=3.0,
    projectile=ProjectileData(speed=470, width=40, height=36, lifetime=1.8),
    description="Großer Feuerball - schwer zu überspringen",
)

GALE_KICK = AttackData(
    name="Wirbeltritt", kind=AttackType.SPECIAL, damage=15, startup=8,
    active=14, recovery=18, reach=56, hit_y=0.45, hit_height=70,
    hitstun=26, blockstun=14, knockback=380, lunge=420, cooldown=3.5,
    description="Drehtritt, der wie ein Windstoß nach vorne gleitet",
)

IAIDO_CUT = AttackData(
    name="Iaido-Schnitt", kind=AttackType.SPECIAL, damage=22, startup=16,
    active=3, recovery=26, reach=150, hit_y=0.40, hit_height=60,
    hitstun=32, blockstun=20, knockback=480, lunge=260, cooldown=4.5,
    description="Blitzschneller Schwertzug mit enormer Reichweite",
)

BANISHING_SEAL = AttackData(
    name="Bannsiegel", kind=AttackType.SPECIAL, damage=10, startup=14,
    active=1, recovery=18, reach=0, hit_y=0.30, hit_height=24,
    hitstun=48, blockstun=12, knockback=120, cooldown=4.0,
    projectile=ProjectileData(speed=300, width=26, height=34, lifetime=2.6),
    description="Langsames Siegel - lähmt den Gegner lange",
)


# --- Roster -----------------------------------------------------------------------
KAGE = CharacterStats(
    name="Kage", title="Der Schattenläufer",
    max_hp=100, damage_mult=1.0, walk_speed=280.0, jump_power=950.0,
    body_color=(40, 40, 60), accent_color=(200, 40, 60),
    special=SHADOW_RUSH,
)

RAIKO = CharacterStats(
    name="Raiko", title="Der Donnermönch",
    max_hp=120, damage_mult=1.2, walk_speed=220.0, jump_power=840.0,
    body_color=(110, 34, 30), accent_color=(240, 200, 60),
    special=THUNDER_HAMMER, width=64, height=128,
)

YUKI = CharacterStats(
    name="Yuki", title="Die Frostklinge",
    max_hp=95, damage_mult=0.95, walk_speed=340.0, jump_power=1020.0,
    body_color=(210, 225, 240), accent_color=(70, 150, 230),
    special=FROST_SHARD, width=54, height=112,
)

TETSU = CharacterStats(
    name="Tetsu", title="Der Eisenberg",
    max_hp=125, damage_mult=1.0, walk_speed=200.0, jump_power=780.0,
    body_color=(85, 90, 95), accent_color=(200, 120, 50),
    special=EARTH_WAVE, width=66, height=130,
)

HANA = CharacterStats(
    name="Hana", title="Die Mondtänzerin",
    max_hp=100, damage_mult=1.0, walk_speed=300.0, jump_power=1100.0,
    body_color=(150, 60, 120), accent_color=(250, 220, 240),
    special=CRESCENT_RISE, width=52, height=116,
)

MAMUSHI = CharacterStats(
    name="Mamushi", title="Die Giftnatter",
    max_hp=90, damage_mult=1.05, walk_speed=260.0, jump_power=930.0,
    body_color=(40, 90, 50), accent_color=(170, 230, 60),
    special=VIPER_FANG, width=54, height=122,
)

REN = CharacterStats(
    name="Ren", title="Die Flammenfaust",
    max_hp=105, damage_mult=1.1, walk_speed=270.0, jump_power=960.0,
    body_color=(196, 64, 34), accent_color=(255, 150, 40),
    special=FLAME_ORB, width=58, height=122,
)

SORA = CharacterStats(
    name="Sora", title="Die Windläuferin",
    max_hp=90, damage_mult=0.95, walk_speed=330.0, jump_power=1080.0,
    body_color=(70, 190, 180), accent_color=(150, 240, 230),
    special=GALE_KICK, width=52, height=114,
)

KURO = CharacterStats(
    name="Kuro", title="Der stille Samurai",
    max_hp=105, damage_mult=1.15, walk_speed=240.0, jump_power=880.0,
    body_color=(34, 38, 60), accent_color=(220, 225, 240),
    special=IAIDO_CUT, width=58, height=126,
)

MEI = CharacterStats(
    name="Mei", title="Die Schreinhüterin",
    max_hp=95, damage_mult=0.95, walk_speed=270.0, jump_power=960.0,
    body_color=(246, 244, 248), accent_color=(214, 40, 52),
    special=BANISHING_SEAL, width=52, height=116,
)

ROSTER: list[CharacterStats] = [KAGE, RAIKO, YUKI, TETSU, HANA, MAMUSHI, REN, SORA, KURO, MEI]


def get_character(name: str) -> CharacterStats:
    """Look up a character by name (case-insensitive)."""
    for character in ROSTER:
        if character.name.lower() == name.lower():
            return character
    raise KeyError(f"Unknown character: {name}")
