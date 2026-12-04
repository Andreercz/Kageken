"""Entry point of Kageken.

Run with ``python main.py``. ``python main.py --wellen`` starts a short
wave-fight demo (one player against several CPU enemies).
"""

from __future__ import annotations

import sys
from pathlib import Path

# Allow ``python main.py`` from any working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.game.game import Game  # noqa: E402


def start_wave_demo(game: Game) -> None:
    """Three waves of growing size - a playground for the wave fight."""
    from src.game.characters import KAGE, RAIKO, REN, SORA, YUKI
    from src.game.settings import Difficulty
    from src.game.wave_fight import WaveFightScene
    from src.game.wave_manager import EnemySpec, Side

    left, right = Side.LEFT, Side.RIGHT
    waves = [
        [EnemySpec(RAIKO, left), EnemySpec(YUKI, right)],
        [EnemySpec(REN, left), EnemySpec(SORA, right), EnemySpec(RAIKO, right)],
        [EnemySpec(YUKI, left, Difficulty.MEDIUM), EnemySpec(REN, left),
         EnemySpec(SORA, right, Difficulty.MEDIUM), EnemySpec(RAIKO, right)],
    ]
    game.change_scene(WaveFightScene(game, KAGE, waves, title="Wellen-Demo",
                                     on_finish=lambda _result: game.go_to_main_menu()))


def main(argv: list[str] | None = None) -> None:
    """Start the game (``--wellen`` jumps straight into the wave demo)."""
    args = sys.argv[1:] if argv is None else argv
    game = Game()
    if "--wellen" in args:
        start_wave_demo(game)
    game.run()


if __name__ == "__main__":
    main()
