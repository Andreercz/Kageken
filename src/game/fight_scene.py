"""The fight itself: two fighters, rounds, timer, HUD and pause menu."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import TYPE_CHECKING

import pygame

from src.ai.data_logger import DataLogger
from src.controllers.base import NO_INPUT, Controller
from src.game import gfx, settings
from src.game.characters import CharacterStats
from src.game.combat import resolve_combat, separate_fighters
from src.game.fighter import Fighter
from src.game.menu import MenuOption, OptionList, dim_surface
from src.game.projectile import Projectile
from src.game.rounds import (
    DRAW,
    FighterStatus,
    RoundEndReason,
    RoundEvent,
    RoundManager,
    RoundPhase,
)
from src.game.scene import Scene
from src.game.ui import (
    MUTED,
    ComboDisplay,
    HealthBar,
    HitSpark,
    draw_banner,
    draw_center_text,
    draw_combo_list,
    draw_hud_backdrop,
    draw_panel,
    draw_round_wins,
    draw_text,
    draw_timer,
)

if TYPE_CHECKING:
    from src.game.game import Game

HITSTOP_FRAMES = 4          # short freeze on a clean hit for impact
SHAKE_FRAMES = 10           # screen shake duration after a clean hit
SHAKE_PER_DAMAGE = 0.45     # px of shake per point of damage
MAX_SHAKE = 9.0
HITSTOP_BLOCK_FRAMES = 2
RESULT_DELAY = 0.6          # seconds between match end and result screen

ANNOUNCE_COLOR = (240, 200, 60)
KO_COLOR = (220, 40, 60)


def status_of(fighter: Fighter) -> FighterStatus:
    """Convert a fighter into the plain status used by the round logic."""
    return FighterStatus(hp=fighter.hp, max_hp=fighter.max_hp, is_ko=fighter.is_ko)


class FightScene(Scene):
    """A full best-of-3 match between two controllers."""

    def __init__(
        self,
        app: Game,
        char1: CharacterStats,
        char2: CharacterStats,
        controller1: Controller,
        controller2: Controller,
        on_exit: Callable[[], None] | None = None,
        p2_label: str = "",
        logger: DataLogger | None = None,
        on_match_end: Callable[[FightScene], None] | None = None,
        exit_label: str | None = None,
    ) -> None:
        """Create a match.

        Args:
            on_exit: Called when the player leaves (pause menu / result screen).
            on_match_end: If set, called with this scene when the match is
                decided, instead of showing the normal result screen
                (tournament and story use it).
            exit_label: Text of the "leave" entry in the pause menu.
        """
        super().__init__(app)
        self.player1 = Fighter(char1, x=settings.SCREEN_WIDTH * 0.3, facing=1)
        self.player2 = Fighter(char2, x=settings.SCREEN_WIDTH * 0.7, facing=-1)
        self.controller1 = controller1
        self.controller2 = controller2
        self.p2_label = p2_label          # e.g. "CPU - Mittel"
        self.logger = logger              # records training data if set
        self.frame = 0                    # logic frame within the round
        self.projectiles: list[Projectile] = []
        controller1.bind(self.player1, self.player2, self)
        controller2.bind(self.player2, self.player1, self)
        self.on_exit = on_exit or app.quit
        self.exit_label = exit_label or ("Hauptmenü" if on_exit else "Beenden")
        self.on_match_end = on_match_end
        self.rounds = RoundManager(rounds_to_win=2, round_time=60.0)
        self.health_bars = [
            HealthBar(self.player1, "left"),
            HealthBar(self.player2, "right"),
        ]
        self.sparks: list[HitSpark] = []
        self.combos = [ComboDisplay("left"), ComboDisplay("right")]
        self.hitstop = 0
        self.match_end_timer = 0.0
        self.paused = False
        self.show_boxes = False
        self.shake_frames = 0
        self.shake_strength = 0.0
        self._canvas: pygame.Surface | None = None
        self.pause_menu = OptionList([
            MenuOption("Fortsetzen", self.resume),
            MenuOption("Match neu starten", self.restart_match),
            MenuOption(self.exit_label, self.leave),
        ])

    # --------------------------------------------------------------- controls
    def resume(self) -> None:
        self.paused = False

    def restart_match(self) -> None:
        """Start a fresh best-of-3 with the same fighters (rematch)."""
        self.rounds.reset()
        if self.logger is not None:
            self.logger.start_match()
        self.match_end_timer = 0.0
        self.paused = False
        self._reset_round()

    def leave(self) -> None:
        """Save recorded data and leave the fight (menu or quit)."""
        self.paused = False
        self.close()
        self.on_exit()

    def close(self) -> None:
        if self.logger is not None:
            self.logger.close()

    def _reset_round(self) -> None:
        for fighter in (self.player1, self.player2):
            fighter.reset()
        for controller in (self.controller1, self.controller2):
            controller.reset()
        for bar in self.health_bars:
            bar.reset()
        for combo in self.combos:
            combo.reset()
        self.sparks.clear()
        self.projectiles.clear()
        self.hitstop = 0
        self.frame = 0

    # ----------------------------------------------------------------- events
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_ESCAPE and not self.rounds.is_match_over:
            self.paused = not self.paused
            self.pause_menu.selected = 0
        elif self.paused:
            self.pause_menu.handle_event(event)
        elif event.key == pygame.K_F1:
            self.show_boxes = not self.show_boxes

    # ----------------------------------------------------------------- update
    def update(self, dt: float) -> None:
        if self.paused:
            return

        for bar in self.health_bars:
            bar.update(dt)
        # each side shows the combo its fighter lands on the opponent
        for combo, victim in zip(self.combos, (self.player2, self.player1), strict=True):
            combo.update(dt, victim.combo_hits, victim.last_hit_by)
        self._mark_winner()
        for spark in self.sparks:
            spark.update()
        self.sparks = [s for s in self.sparks if s.alive]
        if self.shake_frames > 0:
            self.shake_frames -= 1

        if self.rounds.is_match_over:
            self.match_end_timer += dt
            self._step_fighters(dt, allow_input=False)
            if self.match_end_timer >= RESULT_DELAY:
                self._show_result()
            return

        if self.hitstop > 0:
            self.hitstop -= 1
            return

        self._step_fighters(dt, allow_input=self.rounds.fighting)

        for event in self.rounds.update(dt, status_of(self.player1),
                                        status_of(self.player2)):
            if event == RoundEvent.ROUND_START:
                self._reset_round()
            elif event == RoundEvent.ROUND_END and self.logger is not None:
                self.logger.end_round()

    def _mark_winner(self) -> None:
        """The winner of a finished round strikes a victory pose."""
        r = self.rounds
        done = r.phase in (RoundPhase.ROUND_END, RoundPhase.MATCH_END)
        for index, fighter in enumerate((self.player1, self.player2)):
            fighter.victorious = (done and r.round_winner == index
                                  and not fighter.is_ko)

    def _step_fighters(self, dt: float, allow_input: bool) -> None:
        p1, p2 = self.player1, self.player2
        # Always poll controllers so their edge detection stays in sync.
        in1 = self.controller1.get_input()
        in2 = self.controller2.get_input()
        if not allow_input:
            in1 = in2 = NO_INPUT
        elif self.logger is not None:
            self.logger.record_frame(self.frame, self.rounds.round_number,
                                     (p1, p2), (in1, in2), self.projectiles)
        self.frame += 1

        p1.face_towards(p2.x)
        p2.face_towards(p1.x)
        p1.update(in1, dt)
        p2.update(in2, dt)
        separate_fighters(p1, p2)

        self.projectiles += p1.pop_projectiles() + p2.pop_projectiles()
        for projectile in self.projectiles:
            projectile.update(dt)

        # Hits only count while the round is live (no hits after K.O./time).
        if self.rounds.phase == RoundPhase.FIGHT:
            self._resolve_hits()
        self.projectiles = [p for p in self.projectiles if p.alive]

    def _resolve_hits(self) -> None:
        for event in resolve_combat(self.player1, self.player2, self.projectiles):
            self.sparks.append(HitSpark(*event.position, blocked=event.blocked))
            if not event.blocked:
                running = self.shake_strength if self.shake_frames > 0 else 0.0
                self.shake_strength = max(
                    running, min(MAX_SHAKE, event.damage * SHAKE_PER_DAMAGE)
                )
                self.shake_frames = SHAKE_FRAMES
            self.hitstop = max(
                self.hitstop,
                HITSTOP_BLOCK_FRAMES if event.blocked else HITSTOP_FRAMES,
            )

    def _show_result(self) -> None:
        if self.on_match_end is not None:
            self.on_match_end(self)
            return
        from src.game.result_scene import ResultScene  # avoid import cycle

        self.app.change_scene(ResultScene(self.app, self))

    # ------------------------------------------------------------------- draw
    def draw(self, surface: pygame.Surface) -> None:
        if self.shake_frames > 0 and not self.paused:
            # Draw to an off-screen canvas and blit it with a random offset.
            if self._canvas is None or self._canvas.get_size() != surface.get_size():
                self._canvas = pygame.Surface(surface.get_size())
            self.draw_arena(self._canvas)
            fade = self.shake_frames / SHAKE_FRAMES
            amount = self.shake_strength * fade
            offset = (random.uniform(-amount, amount), random.uniform(-amount, amount))
            surface.fill(settings.SHADOW)
            gfx.blit(surface, self._canvas, offset)
            return
        self.draw_arena(surface, announcements=not self.paused)
        if self.paused:
            self._draw_pause(surface)

    def draw_arena(self, surface: pygame.Surface,
                   announcements: bool = True) -> None:
        """Draw stage, fighters, HUD and optionally round announcements."""
        fonts = self.app.fonts
        self.app.stage.draw(surface)
        order = sorted((self.player1, self.player2), key=lambda f: f.is_attacking)
        for fighter in order:
            fighter.draw(surface, self.show_boxes)
        for projectile in self.projectiles:
            projectile.draw(surface)
        for spark in self.sparks:
            spark.draw(surface)
        draw_hud_backdrop(surface)
        for bar in self.health_bars:
            bar.draw(surface, fonts.medium, fonts.small)
        for combo in self.combos:
            combo.draw(surface, fonts)
        draw_timer(surface, fonts.timer, self.rounds.time_left)
        draw_round_wins(surface, self.rounds.wins, self.rounds.rounds_to_win)
        draw_text(surface, f"RUNDE {self.rounds.round_number}", fonts.tiny, MUTED,
                  midtop=(settings.SCREEN_WIDTH // 2, 74))
        if self.p2_label:
            draw_text(surface, self.p2_label.upper(), fonts.tiny, MUTED,
                      topright=(settings.SCREEN_WIDTH - 108, 98))
        if announcements:
            self._draw_announcement(surface)

        draw_text(surface, "ESC Pause   ·   F1 Hitboxen   ·   F11 Vollbild", fonts.tiny,
                  (130, 120, 150), bottomleft=(12, settings.SCREEN_HEIGHT - 8))

    def _draw_announcement(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        r = self.rounds
        if r.phase == RoundPhase.INTRO:
            if r.phase_timer < r.INTRO_TIME * 0.6:
                draw_banner(surface, 232, 84)
                draw_center_text(surface, f"RUNDE {r.round_number}",
                                 fonts.large, ANNOUNCE_COLOR, 194)
            else:
                draw_banner(surface, 232, 130, KO_COLOR)
                draw_center_text(surface, "KAMPF!", fonts.huge, KO_COLOR, 160)
        elif r.phase in (RoundPhase.ROUND_END, RoundPhase.MATCH_END):
            draw_banner(surface, 236, 170, KO_COLOR if r.end_reason == RoundEndReason.KO
                        else ANNOUNCE_COLOR)
            if r.end_reason == RoundEndReason.KO:
                draw_center_text(surface, "K.O.", fonts.huge, KO_COLOR, 150)
            else:
                draw_center_text(surface, "ZEIT!", fonts.huge, ANNOUNCE_COLOR, 150)
            if r.round_winner == DRAW:
                sub = "UNENTSCHIEDEN"
            elif r.round_winner is not None:
                fighter = (self.player1, self.player2)[r.round_winner]
                sub = f"{fighter.stats.name.upper()} GEWINNT DIE RUNDE"
            else:
                sub = ""
            draw_center_text(surface, sub, fonts.medium, settings.WHITE, 282)

    def _draw_pause(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        dim_surface(surface)
        panel = pygame.Rect(0, 0, 320, 250)
        panel.center = (settings.SCREEN_WIDTH // 2 - 200, settings.SCREEN_HEIGHT // 2)
        combos = pygame.Rect(panel.right + 20, 0, 380, 270)
        combos.centery = panel.centery
        draw_combo_list(surface, fonts, combos)
        draw_panel(surface, panel, accent=ANNOUNCE_COLOR)
        draw_text(surface, "PAUSE", fonts.large, ANNOUNCE_COLOR, outline=2,
                  midtop=(panel.centerx, panel.top + 8))
        self.pause_menu.draw(surface, fonts.medium, panel.top + 96, spacing=44,
                             x=panel.centerx)
