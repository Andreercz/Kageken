"""Arena (map) selection between character select and the fight."""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from typing import TYPE_CHECKING

import pygame

from src.game import gfx, settings
from src.game.graphics.arenas import ARENAS, preview
from src.game.menu import BACK_KEYS, CONFIRM_KEYS
from src.game.scene import Scene
from src.game.ui import (
    GOLD,
    INK,
    MUTED,
    PLAYER_COLORS,
    TEXT,
    draw_key_hints,
    draw_medallion,
    draw_text,
)

if TYPE_CHECKING:
    from src.game.characters import CharacterStats
    from src.game.game import Game

PREVIEW = pygame.Rect(208, 66, 544, 306)
CARD_W, CARD_H, CARD_GAP = 84, 48, 8
CARD_TOP = 396
LEFT_KEYS = (pygame.K_LEFT, pygame.K_a)
RIGHT_KEYS = (pygame.K_RIGHT, pygame.K_d)
RANDOM_KEYS = (pygame.K_SPACE,)


class MapSelectScene(Scene):
    """Pick one of the ten arenas; Enter starts the fight there."""

    def __init__(self, app: Game, fighters: tuple[CharacterStats, CharacterStats],
                 on_choose: Callable[[int], None], on_back: Callable[[], None]) -> None:
        super().__init__(app)
        self.fighters = fighters
        self.on_choose = on_choose
        self.on_back = on_back
        self.selected = app.options.arena % len(ARENAS)
        self.time = 0.0
        self.changed_at = 0.0

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key in LEFT_KEYS:
            self._select(self.selected - 1)
        elif event.key in RIGHT_KEYS:
            self._select(self.selected + 1)
        elif event.key in RANDOM_KEYS:
            choices = [i for i in range(len(ARENAS)) if i != self.selected]
            self._select(random.choice(choices))
        elif event.key in CONFIRM_KEYS:
            self.on_choose(self.selected)
        elif event.key in BACK_KEYS:
            self.on_back()

    def _select(self, index: int) -> None:
        self.selected = index % len(ARENAS)
        self.changed_at = self.time

    def update(self, dt: float) -> None:
        self.time += dt

    # ------------------------------------------------------------------- draw
    def _card_rect(self, index: int) -> pygame.Rect:
        total = len(ARENAS) * CARD_W + (len(ARENAS) - 1) * CARD_GAP
        left = (settings.SCREEN_WIDTH - total) // 2
        return pygame.Rect(left + index * (CARD_W + CARD_GAP), CARD_TOP, CARD_W, CARD_H)

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        self.app.stage.draw(surface, dim=170)
        cx = settings.SCREEN_WIDTH // 2
        draw_text(surface, "WÄHLE DIE ARENA", fonts.medium, GOLD, outline=2, midtop=(cx, 6))
        p1, p2 = self.fighters
        draw_text(surface, f"{p1.name.upper()}   VS   {p2.name.upper()}", fonts.small, MUTED,
                  midtop=(cx, 40))
        self._draw_preview(surface)
        self._draw_cards(surface)
        draw_key_hints(surface, fonts.small, [("Links / Rechts", "Wählen"), ("Enter", "Kampf!"),
                                              ("Leertaste", "Zufall"), ("Esc", "Zurück")],
                       settings.SCREEN_HEIGHT - 30)

    def _draw_preview(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        arena = ARENAS[self.selected]
        frame = PREVIEW
        gfx.rect(surface, INK, frame.inflate(10, 10), border_radius=10)
        gfx.blit(surface, preview(arena, frame.size), frame.topleft)
        # Short white flash when switching, then a gold frame
        flash = max(0.0, 1 - (self.time - self.changed_at) * 6)
        if flash > 0:
            overlay = gfx.surface(frame.size, alpha=True)
            overlay.fill((255, 255, 255, int(110 * flash)))
            gfx.blit(surface, overlay, frame.topleft)
        gfx.rect(surface, GOLD, frame.inflate(6, 6), 3, border_radius=8)
        # Name banner across the bottom of the preview
        banner = pygame.Rect(frame.left, frame.bottom - 58, frame.width, 58)
        shade = gfx.surface(banner.size, alpha=True)
        shade.fill((8, 5, 14, 175))
        gfx.blit(surface, shade, banner.topleft)
        draw_text(surface, arena.name.upper(), fonts.medium, TEXT, outline=2,
                  bottomleft=(banner.left + 18, banner.bottom - 22))
        draw_text(surface, arena.subtitle, fonts.small, GOLD,
                  bottomleft=(banner.left + 20, banner.bottom - 5))
        draw_text(surface, f"{self.selected + 1} / {len(ARENAS)}", fonts.label, MUTED,
                  bottomright=(banner.right - 16, banner.bottom - 8))
        # The two fighters at the top corners of the preview
        for i, stats in enumerate(self.fighters):
            x = frame.left + 34 if i == 0 else frame.right - 34
            draw_medallion(surface, stats, (x, frame.top + 34), 24, PLAYER_COLORS[i])

    def _draw_cards(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        for i, arena in enumerate(ARENAS):
            active = i == self.selected
            card = self._card_rect(i).move(0, -5 if active else 0)
            gfx.rect(surface, INK, card.inflate(6, 6), border_radius=7)
            gfx.blit(surface, preview(arena, card.size), card.topleft)
            if active:
                pulse = 0.75 + 0.25 * math.sin(self.time * 6)
                color = tuple(int(c * pulse) for c in GOLD)
                gfx.rect(surface, color, card.inflate(8, 8), 3, border_radius=8)
            else:
                dark = gfx.surface(card.size, alpha=True)
                dark.fill((0, 0, 0, 90))
                gfx.blit(surface, dark, card.topleft)
            draw_text(surface, arena.name, fonts.tiny, TEXT if active else MUTED,
                      midtop=(card.centerx, card.bottom + 6))
