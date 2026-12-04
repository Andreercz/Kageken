"""Common controller interface shared by keyboard and AI controllers.

Every controller produces a :class:`FighterInput` per frame. The fighter only
ever sees this object, so an AI controller has exactly the same possibilities
as a human player (no special privileges).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.game.fighter import Fighter


@dataclass(frozen=True)
class FighterInput:
    """Snapshot of all buttons a fighter can react to in one frame.

    Movement flags (``left``, ``right``, ``jump``, ``crouch``) are *held*
    states. Attack flags are *pressed this frame* (edge triggered).
    """

    left: bool = False
    right: bool = False
    jump: bool = False
    crouch: bool = False
    light: bool = False
    heavy: bool = False
    kick: bool = False
    special: bool = False


NO_INPUT = FighterInput()


class Controller(ABC):
    """Abstract source of :class:`FighterInput` for one fighter."""

    @abstractmethod
    def get_input(self) -> FighterInput:
        """Return the input for the current frame."""

    def bind(self, fighter: Fighter, opponent: Fighter,
             world: Any = None) -> None:
        """Tell the controller which fighter it steers and who the opponent is.

        Keyboard controllers ignore this; AI controllers use it to observe
        the game state (the same information a human sees on screen).
        ``world`` gives access to shared objects such as projectiles.
        """

    def reset(self) -> None:
        """Reset internal state (e.g. at the start of a round)."""
