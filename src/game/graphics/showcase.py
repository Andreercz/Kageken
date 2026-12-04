"""Large animated character figures for menus (main menu, character select)."""

from __future__ import annotations

import pygame

from src.controllers.base import NO_INPUT
from src.game import gfx, settings
from src.game.characters import CharacterStats
from src.game.fighter import Fighter
from src.game.graphics.effects import glow
from src.game.graphics.fighter_renderer import FighterRenderer


class Showcase:
    """One big idle-animated fighter standing on the stage floor."""

    FRAME_TIME = 1 / 30 - 1e-6

    def __init__(self, stats: CharacterStats, x: float, facing: int, zoom: float = 1.8,
                 y: float = settings.GROUND_Y) -> None:
        self.x = x
        self.y = y
        self.facing = facing
        self.zoom = zoom
        self.fighter = self._make_fighter(stats)
        self.renderer = FighterRenderer(stats, zoom)
        self._frame: tuple[pygame.Surface, tuple[int, int]] | None = None
        self._frame_time = 0.0

    def _make_fighter(self, stats: CharacterStats) -> Fighter:
        fighter = Fighter(stats, x=self.x, facing=self.facing)
        fighter.y = self.y
        return fighter

    @property
    def stats(self) -> CharacterStats:
        return self.fighter.stats

    def set_character(self, stats: CharacterStats) -> None:
        """Show another character (keeps the animation clock running)."""
        if stats is self.fighter.stats:
            return
        time = self.fighter.anim_time
        self.fighter = self._make_fighter(stats)
        self.fighter.anim_time = time
        self.renderer = FighterRenderer(stats, self.zoom)
        self._frame = None

    def update(self, dt: float) -> None:
        self.fighter.update(NO_INPUT, dt)
        self.fighter.x, self.fighter.y = self.x, self.y   # stay on the podium

    def draw(self, surface: pygame.Surface, spotlight: bool = True,
             silhouette: bool = False) -> None:
        if self.renderer.scale_key != gfx.SCALE:          # resolution changed
            self.renderer = FighterRenderer(self.stats, self.zoom)
            self._frame = None
        height = self.stats.height * self.zoom
        if spotlight and not silhouette:
            glow(surface, (self.x, self.y - height * 0.45), height * 0.62,
                 self.stats.accent_color, 70)
            glow(surface, (self.x, self.y - 4), height * 0.35, (255, 240, 220), 40)
        if silhouette:
            self.renderer.draw_silhouette(self.fighter, surface)
            return
        # The idle animation is smooth at 30 fps, so every image is used twice.
        now = self.fighter.anim_time
        stale = now - self._frame_time >= self.FRAME_TIME or now < self._frame_time
        if self._frame is None or stale:
            image, _, offset = self.renderer.render(self.fighter)
            self._frame, self._frame_time = (image, offset), now
        image, offset = self._frame
        self.renderer.draw_shadow(self.fighter, surface)
        gfx.blit(surface, image, self.renderer.image_position(self.fighter, offset))
