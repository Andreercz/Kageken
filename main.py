"""Entry point of Kageken. Run with: ``python main.py``."""

from __future__ import annotations

import sys
from pathlib import Path

# Allow ``python main.py`` from any working directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.game.game import Game  # noqa: E402


def main() -> None:
    """Start the game."""
    Game().run()


if __name__ == "__main__":
    main()
