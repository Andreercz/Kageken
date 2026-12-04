"""Balancing helper: let an AI player play story levels without graphics.

Run from the project folder::

    python -m src.story.balance              # all levels, 3 runs each
    python -m src.story.balance 1 5 15 -n 5  # selected levels, 5 runs each

For every level it prints win rate, average remaining HP, average time and
the share of runs that would have earned 2 / 3 stars. The AI player is a
rule-based CPU on "hard" - roughly an experienced human.
"""

from __future__ import annotations

import argparse
import os
import random
import statistics
from dataclasses import dataclass

DT = 1 / 60
MAX_SECONDS = 360.0


@dataclass(frozen=True)
class LevelStats:
    level: int
    runs: int
    win_rate: float
    hp: float
    time: float
    two_stars: float
    three_stars: float
    time_limit: float


def simulate(level_number: int, runs: int = 3, seed: int = 0,
             player_name: str = "Kage") -> LevelStats:
    """Play one level ``runs`` times with an AI player and summarise."""
    from src.controllers.ai_controller import AIController, RuleBasedPolicy
    from src.game.characters import ROSTER
    from src.game.game import Game
    from src.game.settings import AIMode, Difficulty, GameOptions
    from src.game.wave_fight import WaveFightScene, WaveResult
    from src.story.levels import build_waves, get_level
    from src.story.stars import calculate_stars, time_limit

    game = Game()
    game.options = GameOptions(record_fights=False, ai_mode=AIMode.RULES)
    level = get_level(level_number)
    player = next(c for c in ROSTER if c.name == player_name)
    results: list[WaveResult] = []
    for run in range(runs):
        rng = random.Random(seed * 1000 + level_number * 31 + run)
        random.seed(rng.random())           # enemy AIs use the global generator
        finished: list[WaveResult] = []
        controller = AIController(Difficulty.HARD, RuleBasedPolicy(), rng=rng)
        scene = WaveFightScene(game, player, build_waves(level, rng), on_finish=finished.append,
                               max_attackers=level.attackers, player_controller=controller)
        frames = 0
        while not finished and frames < MAX_SECONDS / DT:
            scene.update(DT)
            frames += 1
        results.append(finished[0] if finished else WaveResult(False, 0.0, MAX_SECONDS, 0))
    stars = [calculate_stars(level, r) for r in results]
    wins = [r for r in results if r.won]
    return LevelStats(
        level=level_number, runs=runs, win_rate=len(wins) / runs,
        hp=statistics.mean(r.hp_ratio for r in wins) if wins else 0.0,
        time=statistics.mean(r.time for r in wins) if wins else 0.0,
        two_stars=sum(s >= 2 for s in stars) / runs,
        three_stars=sum(s >= 3 for s in stars) / runs,
        time_limit=time_limit(level))


def main(argv: list[str] | None = None) -> None:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("levels", nargs="*", type=int, help="level numbers (default: all)")
    parser.add_argument("-n", "--runs", type=int, default=3)
    parser.add_argument("--player", default="Kage")
    args = parser.parse_args(argv)
    from src.story.levels import LEVELS

    numbers = args.levels or [lv.number for lv in LEVELS]
    header = ("Lvl", "Sieg", "Leben", "Zeit", "Limit", "2*", "3*")
    print("{:>3}  {:>5}  {:>5}  {:>6}  {:>5}  {:>4}  {:>4}".format(*header))
    for number in numbers:
        s = simulate(number, args.runs, player_name=args.player)
        print(f"{s.level:>3}  {s.win_rate:>5.0%}  {s.hp:>5.0%}  {s.time:>5.0f}s  "
              f"{s.time_limit:>4.0f}s  {s.two_stars:>4.0%}  {s.three_stars:>4.0%}", flush=True)


if __name__ == "__main__":
    main()
