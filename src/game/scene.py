"""Minimal scene system: every screen (menu, fight, result) is a Scene."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

import pygame

if TYPE_CHECKING:
    from src.game.game import Game


class Scene(ABC):
    """Base class for a screen of the game."""

    def __init__(self, app: Game) -> None:
        self.app = app

    def handle_event(self, event: pygame.event.Event) -> None:
        """React to a single pygame event (key presses, etc.)."""

    def update(self, dt: float) -> None:
        """Advance the scene by one fixed logic step of ``dt`` seconds."""

    @abstractmethod
    def draw(self, surface: pygame.Surface) -> None:
        """Render the scene."""

    def close(self) -> None:
        """Release resources / save data when the game shuts down."""
