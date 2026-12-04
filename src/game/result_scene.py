"""Winner screen shown after a match: rematch or leave."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from src.game import settings
from src.game.graphics.showcase import Showcase
from src.game.menu import MenuOption, OptionList, dim_surface
from src.game.rounds import DRAW
from src.game.scene import Scene
from src.game.ui import PLAYER_COLORS, TEXT, draw_medallion, draw_panel, draw_text

if TYPE_CHECKING:
    from src.game.fight_scene import FightScene
    from src.game.fighter import Fighter
    from src.game.game import Game

WIN_COLOR = (240, 200, 60)


class ResultScene(Scene):
    """Shows the match winner over the frozen arena."""

    def __init__(self, app: Game, fight: FightScene) -> None:
        super().__init__(app)
        self.fight = fight
        self.menu = OptionList([
            MenuOption("Revanche", self._rematch),
            MenuOption(fight.exit_label, fight.leave),
        ])
        winner = fight.rounds.match_winner
        self.winner: Fighter | None = None
        self.showcase: Showcase | None = None
        if winner is not None and winner != DRAW:
            self.winner = (fight.player1, fight.player2)[winner]
            self.showcase = Showcase(self.winner.stats, x=250, facing=1, zoom=1.9, y=470)

    @property
    def headline(self) -> str:
        winner = self.fight.rounds.match_winner
        if winner == DRAW or winner is None:
            return "UNENTSCHIEDEN"
        fighter = (self.fight.player1, self.fight.player2)[winner]
        return f"{fighter.stats.name.upper()} SIEGT!"

    def _rematch(self) -> None:
        self.fight.restart_match()
        self.app.change_scene(self.fight)

    def handle_event(self, event: pygame.event.Event) -> None:
        self.menu.handle_event(event)

    def update(self, dt: float) -> None:
        if self.showcase is not None:
            self.showcase.update(dt)

    def close(self) -> None:
        self.fight.close()

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        self.fight.draw_arena(surface, announcements=False)
        dim_surface(surface, 200)
        wins = self.fight.rounds.wins
        p1, p2 = self.fight.player1.stats, self.fight.player2.stats

        if self.showcase is not None and self.winner is not None:
            self.showcase.draw(surface)
            panel = pygame.Rect(470, 110, 430, 300)
            center_x = panel.centerx
            player = 0 if self.winner is self.fight.player1 else 1
            accent = PLAYER_COLORS[player]
        else:
            panel = pygame.Rect(0, 0, 430, 300)
            panel.center = (settings.SCREEN_WIDTH // 2, 260)
            center_x = panel.centerx
            accent = WIN_COLOR
        draw_panel(surface, panel, accent=accent)
        if self.winner is not None:
            draw_text(surface, "SIEG!", fonts.large, WIN_COLOR, outline=2.5,
                      midtop=(center_x, panel.top + 8))
            draw_text(surface, f"{self.winner.stats.name.upper()} gewinnt das Match",
                      fonts.normal, TEXT, midtop=(center_x, panel.top + 76))
        else:
            draw_text(surface, self.headline, fonts.large, WIN_COLOR, outline=2.5,
                      midtop=(center_x, panel.top + 8))

        # Score line with medallions
        y = panel.top + 140
        draw_medallion(surface, p1, (center_x - 130, y), 26, PLAYER_COLORS[0])
        draw_medallion(surface, p2, (center_x + 130, y), 26, PLAYER_COLORS[1])
        draw_text(surface, f"{wins[0]}  :  {wins[1]}", fonts.large, TEXT, outline=2,
                  center=(center_x, y))
        self.menu.draw(surface, fonts.medium, panel.top + 192, spacing=42, x=center_x)
