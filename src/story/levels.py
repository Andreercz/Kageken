"""The 30 story levels - fully data-driven.

Every level is one row in :data:`LEVEL_TABLE`:

* ``waves``      - rounds of enemies as ``"left+right"``, e.g. ``"1+1 2+1"``
                   = wave 1: one from the left, one from the right; wave 2: two
                   from the left, one from the right.
* ``hp`` / ``dmg`` - enemy strength relative to a normal 1-on-1 fighter
                   (regular enemies are weaker because they come in groups).
* ``ai``         - AI difficulty of the enemies.
* ``attackers``  - how many enemies may attack at the same time.

:data:`BOSS_LEVELS` adds (mini-)bosses to the last wave of a level; the
bosses themselves are defined in :mod:`src.story.bosses`.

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
        return len(self.waves)

    @property
    def boss_count(self) -> int:
        return len(self.bosses)


#               name                     waves                          hp    dmg  ai att
LEVEL_TABLE: list[tuple[str, str, float, float, Difficulty, int]] = [
    ("Erste Schritte",          "1+1",                         0.35, 0.45, E, 1),  # 1
    ("Gassenkampf",             "1+0 0+1 1+1",                 0.35, 0.50, E, 1),
    ("Brückenwache",            "2+0 0+2",                     0.40, 0.50, E, 1),
    ("Marktplatz",              "1+1 2+1",                     0.40, 0.55, E, 1),
    ("Tempelhof",               "1+2 1+0",                     0.45, 0.55, E, 1),  # 5
    ("Bambuswald",              "2+2 1+1",                     0.45, 0.60, E, 2),
    ("Nebelpfad",               "2+1 1+2 1+1",                 0.50, 0.60, E, 2),
    ("Hafenviertel",            "2+2 2+2",                     0.50, 0.65, E, 2),
    ("Kirschblütenhain",        "1+1 2+2 1+2",                 0.50, 0.65, M, 2),
    ("Bergpass",                "2+2 1+1 0+1",                 0.55, 0.70, M, 2),  # 10
    ("Laternenfest",            "2+1 1+2 2+2",                 0.55, 0.70, M, 2),
    ("Wasserfall",              "3+0 0+3 2+2",                 0.60, 0.75, M, 2),
    ("Dächerjagd",              "2+2 3+2 2+2",                 0.60, 0.75, M, 2),
    ("Verlassene Mine",         "2+3 3+2 2+2",                 0.65, 0.80, M, 2),
    ("Schattentor",             "2+2 2+2 1+1",                 0.65, 0.80, M, 2),  # 15
    ("Mondscheinufer",          "2+2 3+3",                     0.70, 0.80, M, 2),
    ("Sturmküste",              "3+2 2+3 2+2",                 0.70, 0.85, M, 2),
    ("Eisgipfel",               "2+2 3+3 2+3",                 0.75, 0.85, M, 2),
    ("Geisterdorf",             "3+3 2+2 3+2",                 0.75, 0.90, M, 2),
    ("Rote Festung",            "3+3 2+2 1+1",                 0.80, 0.90, M, 2),  # 20
    ("Drachenbrücke",           "2+2 3+3 3+3",                 0.80, 0.90, H, 2),
    ("Aschefelder",             "3+3 4+2 2+4",                 0.85, 0.95, H, 2),
    ("Donnerschlucht",          "3+3 3+3 3+3",                 0.85, 0.95, H, 2),
    ("Kaiserpalast",            "4+3 3+4 3+3",                 0.90, 1.00, H, 3),
    ("Thronsaal",               "3+3 3+3 1+1",                 0.90, 1.00, H, 3),  # 25
    ("Schattenmeer",            "4+4 3+3 4+3",                 0.95, 1.00, H, 3),
    ("Sternenturm",             "3+4 4+3 4+4",                 0.95, 1.05, H, 3),
    ("Leere",                   "4+4 4+4 3+3",                 1.00, 1.05, H, 3),
    ("Vorhof der Schatten",     "4+4 4+4 4+4",                 1.00, 1.10, H, 3),
    ("Herz der Finsternis",     "3+3 4+4 1+1",                 1.05, 1.10, H, 3),  # 30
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
    for boss_id in level.bosses:                 # bosses join the final wave
        waves[-1].append(boss_spec(get_boss(boss_id)))
    return waves


def boss_names(level: LevelDef) -> list[tuple[str, bool]]:
    """(name, is main boss) of the level's bosses, for the menus."""
    return [(get_boss(b).name, get_boss(b).is_main_boss) for b in level.bosses]
