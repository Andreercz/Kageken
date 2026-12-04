"""Star rating of a story level - all criteria in one place.

* 1 star  - level cleared
* 2 stars - cleared with more than ``hp_threshold`` of the health left
* 3 stars - additionally faster than the level's time limit

The time limit grows with the number of enemies (and is longer for boss
levels), see :func:`time_limit`. Change :data:`STAR_RULES` to rebalance.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.game.wave_fight import WaveResult
    from src.story.levels import LevelDef


@dataclass(frozen=True)
class StarRules:
    """Thresholds for the star rating."""

    hp_threshold: float = 0.5        # "more than 50 % HP left"
    time_base: float = 20.0          # seconds every level gets for free
    time_per_enemy: float = 9.0      # extra seconds per enemy
    time_per_wave: float = 3.0       # banner + walking in per wave
    boss_bonus: float = 35.0         # extra seconds when a (mini-)boss appears


STAR_RULES = StarRules()


def time_limit(level: LevelDef, rules: StarRules = STAR_RULES) -> float:
    """Seconds allowed for the third star (rounded to 5 s)."""
    seconds = (rules.time_base + rules.time_per_enemy * level.enemy_count
               + rules.time_per_wave * level.wave_count)
    if level.boss_count:
        seconds += rules.boss_bonus * level.boss_count
    return float(round(seconds / 5) * 5)


@dataclass(frozen=True)
class Criterion:
    """One line on the result screen."""

    text: str
    achieved: bool


def criteria(level: LevelDef, result: WaveResult,
             rules: StarRules = STAR_RULES) -> list[Criterion]:
    """The three star conditions and whether they were met."""
    limit = time_limit(level, rules)
    percent = round(rules.hp_threshold * 100)
    minutes, seconds = divmod(int(limit), 60)
    cleared = result.won
    healthy = cleared and result.hp_ratio > rules.hp_threshold
    fast = healthy and result.time < limit
    return [
        Criterion("Level geschafft", cleared),
        Criterion(f"Mehr als {percent} % Leben übrig", healthy),
        Criterion(f"... und schneller als {minutes}:{seconds:02d}", fast),
    ]


def calculate_stars(level: LevelDef, result: WaveResult,
                    rules: StarRules = STAR_RULES) -> int:
    """0 (lost) to 3 stars."""
    return sum(c.achieved for c in criteria(level, result, rules))
