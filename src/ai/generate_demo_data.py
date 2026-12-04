"""Generate demo training data by letting AI fight AI (headless).

Use this only to try out the pipeline before enough real fights were
recorded. Demo rows are marked with ``mode = "sim"`` and written to files
named ``demo_*.csv``, so they can always be told apart from real player data.

``--inject-errors`` deliberately corrupts a copy of the data with typical
problems (missing values, wrong formats, out-of-range values, duplicates,
old versions) to demonstrate the data quality check.

Usage::

    python -m src.ai.generate_demo_data --matches 20 --inject-errors
"""

from __future__ import annotations

import argparse
import os
import random
from collections.abc import Sequence
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pandas as pd  # noqa: E402

from src.ai.data_logger import RAW_DIR, DataLogger  # noqa: E402
from src.controllers.ai_controller import AIController  # noqa: E402
from src.game.characters import ROSTER  # noqa: E402
from src.game.settings import Difficulty  # noqa: E402

MAX_FRAMES = 60 * 60 * 4


def simulate(matches: int, out_dir: Path = RAW_DIR, seed: int = 0) -> Path:
    """Play ``matches`` AI-vs-AI matches and record both sides."""
    from src.game.fight_scene import FightScene
    from src.game.game import Game
    from src.game.result_scene import ResultScene

    rng = random.Random(seed)
    app = Game()
    logger = DataLogger(mode="sim", recorded_slots=(1, 2), out_dir=out_dir,
                        file_prefix="demo")
    for _ in range(matches):
        c1, c2 = rng.choice(ROSTER), rng.choice(ROSTER)
        d1, d2 = rng.choice(list(Difficulty)), rng.choice(list(Difficulty))
        fight = FightScene(
            app, c1, c2,
            AIController(d1, rng=random.Random(rng.random())),
            AIController(d2, rng=random.Random(rng.random())),
            logger=logger,
        )
        logger.start_match()
        app.change_scene(fight)
        for _ in range(MAX_FRAMES):
            fight.update(1 / 60)
            if isinstance(app.scene, ResultScene):
                break
    logger.close()
    return logger.path


def inject_errors(path: Path, seed: int = 0, share: float = 0.04) -> Path:
    """Write a corrupted copy ``<name>_dirty.csv`` with typical data problems."""
    rng = random.Random(seed)
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    n = len(df)

    def pick(k_share: float = share) -> list[int]:
        return rng.sample(range(n), max(1, int(n * k_share)))

    for i in pick():                                   # completeness
        df.loc[i, rng.choice(["distance", "own_hp", "action", "opp_blocking"])] = ""
    for i in pick():                                   # consistency: formats
        df.loc[i, "opp_attacking"] = rng.choice(["1", "0", "yes", "true", "FALSE"])
    for i in pick():
        df.loc[i, "action"] = df.loc[i, "action"].upper() + " "
    for i in pick(share / 2):                          # consistency: types
        df.loc[i, "distance"] = rng.choice(["abc", "n/a", "12,5"])
    for i in pick(share / 2):                          # validity: correctable
        df.loc[i, "own_hp"] = str(float(df.loc[i, "own_max_hp"]) + 12)
    for i in pick(share / 2):                          # validity: not correctable
        df.loc[i, "distance"] = str(-rng.randint(5, 80))
    for i in pick(share / 3):
        df.loc[i, "action"] = "dance"
    for i in pick():                                   # timeliness
        df.loc[i, "game_version"] = "0.0.9"
    duplicates = df.iloc[pick()]                       # uniqueness
    df = pd.concat([df, duplicates], ignore_index=True)

    dirty = path.with_name(path.stem + "_dirty.csv")
    df.sample(frac=1.0, random_state=seed).to_csv(dirty, index=False)
    path.unlink()  # keep only the dirty version to avoid double data
    return dirty


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate Kageken demo data")
    parser.add_argument("--matches", type=int, default=20)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--inject-errors", action="store_true")
    parser.add_argument("--out-dir", type=Path, default=RAW_DIR)
    args = parser.parse_args(argv)

    path = simulate(args.matches, args.out_dir, args.seed)
    if args.inject_errors:
        path = inject_errors(path, args.seed)
    rows = sum(1 for _ in path.open(encoding="utf-8")) - 1
    print(f"{rows} Zeilen geschrieben: {path}")


if __name__ == "__main__":
    main()
