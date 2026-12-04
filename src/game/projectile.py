"""Projectiles fired by special attacks."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from src.game import settings
from src.game.attacks import AttackData

if TYPE_CHECKING:
    from src.game.fighter import Fighter


class Projectile:
    """A moving hitbox owned by a fighter."""

    def __init__(self, owner: Fighter, attack: AttackData, x: float, y: float,
                 direction: int) -> None:
        if attack.projectile is None:
            raise ValueError("attack has no projectile data")
        self.owner = owner
        self.owner_stats = owner.stats   # look at launch time (bosses change stats)
        self.attack = attack
        self.data = attack.projectile
        self.x = x
        self.y = y                       # vertical centre
        self.direction = direction
        self.age = 0.0
        self.alive = True

    @property
    def rect(self) -> pygame.Rect:
        rect = pygame.Rect(0, 0, self.data.width, self.data.height)
        rect.center = (int(self.x), int(self.y))
        return rect

    def update(self, dt: float) -> None:
        self.x += self.direction * self.data.speed * dt
        self.age += dt
        off_screen = self.x < -50 or self.x > settings.SCREEN_WIDTH + 50
        if self.age >= self.data.lifetime or off_screen:
            self.alive = False

    def draw(self, surface: pygame.Surface) -> None:
        """Draw in the visual style of the owner's special attack."""
        from src.game.graphics.effects import draw_projectile

        draw_projectile(surface, self, self.age)
