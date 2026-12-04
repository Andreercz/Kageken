"""Enemy waves for the story mode.

A level consists of several waves. Every wave lists the enemies that enter
from the left and from the right. :class:`WaveManager` decides *when* each
enemy spawns: a short announcement before every wave, then the enemies come
in one after another (alternating sides). The next wave starts as soon as
every enemy of the current one is defeated.

The manager is pure logic - the scene asks it every frame which enemies to
spawn and tells it how many enemies are still alive.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from src.game.characters import CharacterStats
from src.game.settings import Difficulty

WAVE_INTRO = 1.6       # seconds the "WELLE n" banner is shown before spawning
SPAWN_GAP = 0.7        # seconds between two enemies of the same wave


class EnemyBrain(Protocol):
    """Extra behaviour of special enemies (boss attack patterns, phase 2)."""

    def update(self, special_cooldown: float, hp_ratio: float,
               busy: bool = False) -> tuple[CharacterStats | None, str]:
        """Return new stats (or None) and an event name (``""`` = nothing)."""


class Side(str, Enum):
    LEFT = "left"
    RIGHT = "right"


@dataclass(frozen=True)
class EnemySpec:
    """One enemy to spawn.

    Attributes:
        stats: Character stats, already scaled (HP, damage, size).
        side: Screen edge the enemy enters from.
        difficulty: AI difficulty of this enemy.
        rank: ``normal`` | ``miniboss`` | ``boss`` (affects HUD and looks).
        title: Name shown above a (mini-)boss.
        brain: Optional factory for extra behaviour (bosses).
    """

    stats: CharacterStats
    side: Side
    difficulty: Difficulty = Difficulty.EASY
    rank: str = "normal"
    title: str = ""
    brain: Callable[[], EnemyBrain] | None = None

    @property
    def is_boss(self) -> bool:
        return self.rank in ("miniboss", "boss")


class WavePhase(str, Enum):
    INTRO = "intro"          # banner before the wave
    SPAWNING = "spawning"    # enemies are entering
    FIGHTING = "fighting"    # everybody is in, waiting until all are defeated
    CLEARED = "cleared"      # all waves defeated


def interleave(wave: Sequence[EnemySpec]) -> list[EnemySpec]:
    """Spawn order that alternates between left and right enemies.

    Bosses always come last, after the regular enemies of their wave.
    """
    regular = [e for e in wave if not e.is_boss]
    left = [e for e in regular if e.side == Side.LEFT]
    right = [e for e in regular if e.side == Side.RIGHT]
    order: list[EnemySpec] = []
    for i in range(max(len(left), len(right))):
        if i < len(left):
            order.append(left[i])
        if i < len(right):
            order.append(right[i])
    return order + [e for e in wave if e.is_boss]


class WaveManager:
    """Hands out enemies wave by wave."""

    def __init__(self, waves: Sequence[Sequence[EnemySpec]]) -> None:
        if not waves or any(not wave for wave in waves):
            raise ValueError("a level needs at least one wave and no empty waves")
        self.waves = [list(wave) for wave in waves]
        self.wave_index = 0
        self.phase = WavePhase.INTRO
        self.timer = 0.0
        self._queue: list[EnemySpec] = interleave(self.waves[0])
        self.spawned_total = 0

    @property
    def wave_number(self) -> int:
        """1-based number of the current wave."""
        return self.wave_index + 1

    @property
    def total_waves(self) -> int:
        return len(self.waves)

    @property
    def total_enemies(self) -> int:
        return sum(len(w) for w in self.waves)

    @property
    def cleared(self) -> bool:
        return self.phase == WavePhase.CLEARED

    @property
    def is_last_wave(self) -> bool:
        return self.wave_index == len(self.waves) - 1

    def update(self, dt: float, enemies_alive: int) -> list[EnemySpec]:
        """Advance the timers; return the enemies that enter this frame."""
        self.timer += dt
        if self.phase == WavePhase.INTRO:
            if self.timer >= WAVE_INTRO:
                self.phase, self.timer = WavePhase.SPAWNING, SPAWN_GAP   # first one at once
            return []
        if self.phase == WavePhase.SPAWNING:
            if self.timer < SPAWN_GAP:
                return []
            self.timer = 0.0
            spec = self._queue.pop(0)
            self.spawned_total += 1
            if not self._queue:
                self.phase = WavePhase.FIGHTING
            return [spec]
        if self.phase == WavePhase.FIGHTING and enemies_alive == 0:
            if self.is_last_wave:
                self.phase = WavePhase.CLEARED
            else:
                self.wave_index += 1
                self._queue = interleave(self.waves[self.wave_index])
                self.phase, self.timer = WavePhase.INTRO, 0.0
        return []
