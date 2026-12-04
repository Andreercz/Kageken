"""The 30 story levels - fully data-driven.

Every level is one row in :data:`LEVEL_TABLE`:

* ``waves``      - rounds of enemies as ``"left+right"``, e.g. ``"1+1 2+1"``
                   = wave 1: one from the left, one from the right; wave 2: two
                   from the left, one from the right.
* ``hp`` / ``dmg`` - enemy strength relative to a normal 1-on-1 fighter
                   (regular enemies are weaker because they come in groups).
* ``ai``         - AI difficulty of the enemies.
* ``attackers``  - how many enemies may attack at the same time.

:data:`BOSS_LEVELS` adds (mini-)bosses as an extra final wave; the bosses
themselves are defined in :mod:`src.story.bosses`.

To change the balancing only this table has to be edited.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace

from src.game.characters import ROSTER, CharacterStats
from src.game.graphics.arenas import ARENAS
from src.game.settings import Difficulty
from src.game.wave_manager import EnemySpec, Side
from src.story.bosses import boss_spec, get_boss

E, M, H = Difficulty.EASY, Difficulty.MEDIUM, Difficulty.HARD


@dataclass(frozen=True)
class WaveDef:
    """Number of enemies entering from each side in one wave."""

    left: int
    right: int

    @property
    def count(self) -> int:
        return self.left + self.right


@dataclass(frozen=True)
class LevelDef:
    """One story level."""

    number: int
    name: str
    waves: tuple[WaveDef, ...]
    hp: float
    dmg: float
    ai: Difficulty
    attackers: int
    bosses: tuple[str, ...] = ()     # ids from src/story/bosses.py (last wave)

    @property
    def arena(self) -> int:
        """Arena index - the story walks through all arenas in turn."""
        return (self.number - 1) % len(ARENAS)

    @property
    def enemy_count(self) -> int:
        return sum(w.count for w in self.waves) + len(self.bosses)

    @property
    def wave_count(self) -> int:
        """Number of waves including the boss wave."""
        return len(self.waves) + (1 if self.bosses else 0)

    @property
    def boss_count(self) -> int:
        return len(self.bosses)


#     name                      waves                 hp    dmg   ai att
LEVEL_TABLE: list[tuple[str, str, float, float, Difficulty, int]] = [
    ("Erste Schritte",           "1+1",                0.35, 0.40, E, 1),  # 1
    ("Gassenkampf",              "1+0 0+1",            0.36, 0.41, E, 1),
    ("Brückenwache",             "1+1 1+0",            0.37, 0.42, E, 1),
    ("Marktplatz",               "1+1 1+0",            0.38, 0.42, E, 1),
    ("Tempelhof",                "1+0 0+1",            0.40, 0.43, E, 1),  # 5
    ("Bambuswald",               "1+1 1+1",            0.41, 0.44, E, 1),
    ("Nebelpfad",                "1+1 1+0 0+1",        0.42, 0.45, E, 1),
    ("Hafenviertel",             "1+1 1+0 0+1",        0.43, 0.45, E, 1),
    ("Kirschblütenhain",         "1+1 1+1 0+1",        0.44, 0.46, E, 1),
    ("Bergpass",                 "1+0 1+0 0+1",        0.45, 0.47, E, 1),  # 10
    ("Laternenfest",             "1+1 1+1 0+1",        0.46, 0.48, E, 1),
    ("Wasserfall",               "1+1 1+1 1+1",        0.48, 0.48, E, 1),
    ("Dächerjagd",               "1+1 1+1 1+1",        0.49, 0.49, E, 1),
    ("Verlassene Mine",          "1+1 1+1 1+1",        0.50, 0.50, E, 2),
    ("Schattentor",              "1+1 1+1 0+1",        0.51, 0.51, E, 2),  # 15
    ("Mondscheinufer",           "1+2 1+1 1+1",        0.52, 0.51, E, 2),
    ("Sturmküste",               "1+2 1+1 1+1",        0.53, 0.52, E, 2),
    ("Eisgipfel",                "1+2 2+1 1+1",        0.54, 0.53, E, 2),
    ("Geisterdorf",              "1+2 2+1 1+1",        0.55, 0.54, E, 2),
    ("Rote Festung",             "1+1 1+1 1+1",        0.57, 0.54, E, 2),  # 20
    ("Drachenbrücke",            "1+2 2+1 1+2",        0.58, 0.55, E, 2),
    ("Aschefelder",              "1+2 2+1 1+2",        0.59, 0.56, M, 2),
    ("Donnerschlucht",           "1+2 2+1 1+2",        0.60, 0.57, M, 2),
    ("Kaiserpalast",             "2+2 2+1 1+2",        0.61, 0.57, M, 2),
    ("Thronsaal",                "1+2 2+1 1+1",        0.62, 0.58, M, 2),  # 25
    ("Schattenmeer",             "1+2 2+1 1+1 1+1",    0.63, 0.59, M, 2),
    ("Sternenturm",              "1+2 2+1 1+2 1+1",    0.65, 0.60, M, 2),
    ("Leere",                    "1+2 2+1 1+2 1+1",    0.66, 0.60, M, 2),
    ("Vorhof der Schatten",      "1+2 2+1 1+2 1+1",    0.67, 0.61, M, 2),
    ("Herz der Finsternis",      "1+2 2+1 1+1 1+1",    0.68, 0.62, M, 2),  # 30
]

# Mini-bosses every 5 levels, big bosses in level 15 and 30 (ids from bosses.py).
BOSS_LEVELS: dict[int, tuple[str, ...]] = {
    5: ("gorou",), 10: ("kitsune",), 15: ("shogun",),
    20: ("raijin",), 25: ("yukionna",), 30: ("kagemaru",),
}


def parse_waves(text: str) -> tuple[WaveDef, ...]:
    """``"1+1 2+0"`` -> ``(WaveDef(1, 1), WaveDef(2, 0))``."""
    waves = []
    for part in text.split():
        left, right = part.split("+")
        waves.append(WaveDef(int(left), int(right)))
    return tuple(waves)


LEVELS: list[LevelDef] = [
    LevelDef(i + 1, name, parse_waves(waves), hp, dmg, ai, att, BOSS_LEVELS.get(i + 1, ()))
    for i, (name, waves, hp, dmg, ai, att) in enumerate(LEVEL_TABLE)
]


def get_level(number: int) -> LevelDef:
    """Level by its 1-based number."""
    if not 1 <= number <= len(LEVELS):
        raise ValueError(f"there is no level {number}")
    return LEVELS[number - 1]


def scale_enemy(stats: CharacterStats, hp: float, dmg: float) -> CharacterStats:
    """Copy of a roster character with scaled health and damage."""
    return replace(stats, max_hp=max(1, round(stats.max_hp * hp)),
                   damage_mult=round(stats.damage_mult * dmg, 3))


def build_waves(level: LevelDef, rng: random.Random | None = None) -> list[list[EnemySpec]]:
    """Concrete enemies for a level (random characters from the roster)."""
    rng = rng or random.Random()
    waves: list[list[EnemySpec]] = []
    for wave in level.waves:
        specs = []
        for side, count in ((Side.LEFT, wave.left), (Side.RIGHT, wave.right)):
            for _ in range(count):
                stats = scale_enemy(rng.choice(ROSTER), level.hp, level.dmg)
                specs.append(EnemySpec(stats, side, level.ai))
        waves.append(specs)
    if level.bosses:                             # bosses get their own final wave
        waves.append([boss_spec(get_boss(boss_id)) for boss_id in level.bosses])
    return waves


def boss_names(level: LevelDef) -> list[tuple[str, bool]]:
    """(name, is main boss) of the level's bosses, for the menus."""
    return [(get_boss(b).name, get_boss(b).is_main_boss) for b in level.bosses]
