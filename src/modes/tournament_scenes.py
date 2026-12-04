"""Tournament screens: character choice, bracket, fights and the final result."""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import pygame

from src.ai.data_logger import DataLogger
from src.controllers.keyboard_controller import KeyboardController
from src.game import gfx, settings
from src.game.characters import CharacterStats
from src.game.graphics.arenas import ARENAS
from src.game.graphics.showcase import Showcase
from src.game.menu import BACK_KEYS, CONFIRM_KEYS, MenuOption, OptionList
from src.game.opponents import cpu_controller
from src.game.rounds import DRAW
from src.game.scene import Scene
from src.game.settings import GameMode
from src.game.ui import (
    GOLD,
    INK,
    MUTED,
    PLAYER_COLORS,
    TEXT,
    draw_key_hints,
    draw_medallion,
    draw_panel,
    draw_text,
)
from src.modes.tournament import ROUND_NAMES, SIZE, Tournament

if TYPE_CHECKING:
    from src.game.fight_scene import FightScene
    from src.game.game import Game

SLOT_W, SLOT_H = 132, 30
TOP, STEP = 96, 46               # first-round slots: y of slot 0 and spacing
COLUMNS_LEFT = (10, 156, 302)    # x of round 1-3 slots on the left half
COLUMNS_RIGHT = (818, 672, 526)  # ... and on the right half
OUT_COLOR = (90, 80, 104)
LINE = (92, 78, 116)
WIN_LINE = GOLD


def start_tournament(app: Game, rng: random.Random | None = None) -> None:
    """Open the character selection; the bracket follows after the choice."""
    from src.game.character_select import CharacterSelectScene

    def begin(stats: CharacterStats) -> None:
        app.change_scene(BracketScene(app, Tournament.create(stats, rng)))

    app.change_scene(CharacterSelectScene(
        app, GameMode.PVAI, single=True, heading="TURNIER - WÄHLE DEINEN KÄMPFER",
        info=("16 Kämpfer im K.-o.-System.", "4 Siege bis zum Pokal.",
              "Die KI wird jede Runde stärker."),
        on_confirm=begin, on_back=app.go_to_main_menu))


def slot_position(round_index: int, slot: int) -> tuple[float, float]:
    """Top-left corner of a participant slot (``slot`` counts within the round)."""
    per_side = SIZE // 2 >> round_index          # 8, 4, 2 slots per half
    left_half = slot < per_side
    local = slot if left_half else slot - per_side
    span = STEP * (2 ** round_index)
    y = TOP + local * span + (span - STEP) / 2
    x = (COLUMNS_LEFT if left_half else COLUMNS_RIGHT)[round_index]
    return x, y


class BracketScene(Scene):
    """Shows the bracket before each of the player's fights."""

    def __init__(self, app: Game, tournament: Tournament) -> None:
        super().__init__(app)
        self.tournament = tournament
        self.time = 0.0
        self.confirm_quit = False

    # --------------------------------------------------------------- events
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if self.confirm_quit:
            if event.key in CONFIRM_KEYS:
                self.app.go_to_main_menu()
            elif event.key in BACK_KEYS:
                self.confirm_quit = False
            return
        if event.key in CONFIRM_KEYS:
            self.start_fight()
        elif event.key in BACK_KEYS:
            self.confirm_quit = True

    def update(self, dt: float) -> None:
        self.time += dt

    def start_fight(self) -> None:
        """Fight the current opponent on a random arena."""
        from src.game.fight_scene import FightScene

        t = self.tournament
        opponent = t.opponent()
        assert opponent is not None
        controller, kind = cpu_controller(self.app.options, t.difficulty)
        self.app.set_arena(t.rng.randrange(len(ARENAS)), remember=False)
        logger = None
        if self.app.options.record_fights:
            logger = DataLogger(mode=GameMode.PVAI.value, recorded_slots=(1,))
        player = t.participants[t.player_index]
        self.app.change_scene(FightScene(
            self.app, player.stats, opponent.stats,
            KeyboardController(self.app.key_bindings()[0]), controller,
            on_exit=self.app.go_to_main_menu,
            p2_label=f"{opponent.name} - {t.round_name} - {kind}",
            logger=logger, on_match_end=self.match_over, exit_label="Turnier aufgeben"))

    def match_over(self, fight: FightScene) -> None:
        """Called by the fight: enter the result and continue the tournament."""
        winner = fight.rounds.match_winner
        if winner == DRAW or winner is None:     # a draw is fought again
            fight.restart_match()
            self.app.change_scene(fight)
            return
        fight.close()
        self.tournament.record_player_result(winner == 0)
        if self.tournament.finished:
            self.app.change_scene(TournamentEndScene(self.app, self.tournament))
        else:
            self.app.change_scene(BracketScene(self.app, self.tournament))

    # ------------------------------------------------------------------ draw
    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        t = self.tournament
        self.app.stage.draw(surface, dim=175)
        cx = settings.SCREEN_WIDTH // 2
        draw_text(surface, "TURNIER", fonts.medium, GOLD, outline=2, midtop=(cx, 4))
        draw_text(surface, f"{t.round_name}  ·  KI: {t.difficulty.label}", fonts.normal, TEXT,
                  outline=1, midtop=(cx, 38))
        draw_bracket(surface, fonts, t, self.time)
        opponent = t.opponent()
        if opponent is not None:
            draw_text(surface, f"Dein Gegner: {opponent.name} ({opponent.stats.name})",
                      fonts.normal, PLAYER_COLORS[1], outline=1.5,
                      midtop=(cx, settings.SCREEN_HEIGHT - 66))
        if self.confirm_quit:
            box = pygame.Rect(0, 0, 420, 120)
            box.center = (cx, 270)
            draw_panel(surface, box, accent=PLAYER_COLORS[0], alpha=240)
            draw_text(surface, "Turnier wirklich abbrechen?", fonts.menu, TEXT,
                      midtop=(cx, box.top + 22))
            draw_text(surface, "Enter = Ja   ·   Esc = Nein", fonts.small, MUTED,
                      midtop=(cx, box.top + 72))
        draw_key_hints(surface, fonts.small, [("Enter", "Kampf!"), ("Esc", "Abbrechen")],
                       settings.SCREEN_HEIGHT - 30)


def draw_bracket(surface: pygame.Surface, fonts, tournament: Tournament,  # noqa: ANN001
                 time: float) -> None:
    """Draw all rounds with connector lines; eliminated fighters are greyed out."""
    t = tournament
    for r in range(len(t.rounds), 3):           # rounds still to come: empty slots
        for slot in range(SIZE >> r):
            x, y = slot_position(r, slot)
            rect = pygame.Rect(round(x), round(y), SLOT_W, SLOT_H)
            gfx.rect(surface, (34, 28, 46), rect, border_radius=6)
            gfx.rect(surface, LINE, rect, 1, border_radius=6)
    for r, matches in enumerate(t.rounds[:3]):
        for m_index, match in enumerate(matches):
            for k, participant in enumerate((match.a, match.b)):
                slot = m_index * 2 + k
                x, y = slot_position(r, slot)
                _connector(surface, r, slot, x, y, match.winner == participant)
                _slot(surface, fonts, t, participant, x, y, time)
    _draw_final(surface, fonts, t, time)


def _connector(surface: pygame.Surface, r: int, slot: int, x: float, y: float,
               advanced: bool) -> None:
    """Elbow line from a slot towards the next round."""
    per_side = SIZE // 2 >> r
    left_half = slot < per_side
    tx: float
    ty: float
    if r == 2:
        tx = 480 - SLOT_W / 2 if left_half else 480 + SLOT_W / 2
        ty = 273
    else:
        nx, ny = slot_position(r + 1, slot // 2)
        tx = nx if left_half else nx + SLOT_W
        ty = ny + SLOT_H / 2
    sx = x + SLOT_W if left_half else x
    sy = y + SLOT_H / 2
    mid = (sx + tx) / 2
    color = WIN_LINE if advanced else LINE
    width = 2.5 if advanced else 1.5
    gfx.lines(surface, color, False, [(sx, sy), (mid, sy), (mid, ty), (tx, ty)], width)


def _slot(surface: pygame.Surface, fonts, t: Tournament, index: int,  # noqa: ANN001
          x: float, y: float, time: float) -> None:
    person = t.participants[index]
    out = t.is_out(index)
    rect = pygame.Rect(round(x), round(y), SLOT_W, SLOT_H)
    gfx.rect(surface, INK, rect.inflate(4, 4), border_radius=7)
    gfx.rect(surface, (30, 24, 40) if out else (50, 40, 66), rect, border_radius=6)
    if person.is_player:
        pulse = 0.6 + 0.4 * math.sin(time * 5) if not out else 0.5
        color = tuple(int(c * pulse) for c in PLAYER_COLORS[0])
        gfx.rect(surface, color, rect.inflate(4, 4), 2, border_radius=7)
    draw_medallion(surface, person.stats, (rect.left + 15, rect.centery), 11,
                   PLAYER_COLORS[0] if person.is_player else person.stats.accent_color)
    text_color = OUT_COLOR if out else (TEXT if not person.is_player else (255, 214, 220))
    draw_text(surface, person.name, fonts.small, text_color,
              midleft=(rect.left + 31, rect.centery - 6))
    draw_text(surface, person.stats.name, fonts.tiny, OUT_COLOR if out else MUTED,
              midleft=(rect.left + 31, rect.centery + 7))
    if out:
        gfx.line(surface, (150, 60, 80), (rect.left + 28, rect.centery),
                 (rect.right - 6, rect.centery), 1.5)


def _draw_final(surface: pygame.Surface, fonts, t: Tournament, time: float) -> None:  # noqa: ANN001
    cx = 480
    draw_trophy(surface, (cx, 168), 0.55, time)
    draw_text(surface, "FINALE", fonts.label, GOLD, outline=1, midtop=(cx, 236))
    if len(t.rounds) < len(ROUND_NAMES):
        draw_text(surface, "?  vs  ?", fonts.small, MUTED, midtop=(cx, 262))
        return
    final = t.rounds[-1][0]
    for k, index in enumerate((final.a, final.b)):
        _slot(surface, fonts, t, index, cx - SLOT_W / 2, 258 + k * 40, time)


def draw_trophy(surface: pygame.Surface, center: tuple[float, float], scale: float,
                time: float) -> None:
    """Golden cup drawn from shapes (base at the bottom, ``center`` = cup middle)."""
    cx, cy = center
    k = scale
    gold, dark, light = (240, 190, 60), (170, 120, 30), (255, 236, 150)
    from src.game.graphics.effects import glow

    glow(surface, (cx, cy), 90 * k, (255, 200, 90), int(90 + 30 * math.sin(time * 3)))
    for side in (-1, 1):   # handles
        gfx.circle(surface, dark, (cx + side * 46 * k, cy - 18 * k), 20 * k, max(2, 9 * k))
    cup = [(cx - 50 * k, cy - 58 * k), (cx + 50 * k, cy - 58 * k), (cx + 40 * k, cy),
           (cx + 14 * k, cy + 26 * k), (cx - 14 * k, cy + 26 * k), (cx - 40 * k, cy)]
    gfx.polygon(surface, dark, [(px + 3 * k, py + 3 * k) for px, py in cup])
    gfx.polygon(surface, gold, cup)
    gfx.ellipse(surface, dark, (cx - 50 * k, cy - 66 * k, 100 * k, 16 * k))
    gfx.polygon(surface, light, [(cx - 34 * k, cy - 50 * k), (cx - 22 * k, cy - 50 * k),
                                 (cx - 18 * k, cy - 6 * k), (cx - 28 * k, cy - 8 * k)])
    gfx.rect(surface, gold, (cx - 7 * k, cy + 24 * k, 14 * k, 22 * k))
    gfx.rect(surface, dark, (cx - 34 * k, cy + 44 * k, 68 * k, 12 * k), border_radius=3)
    gfx.rect(surface, gold, (cx - 44 * k, cy + 54 * k, 88 * k, 14 * k), border_radius=3)
    gfx.circle(surface, (230, 60, 80), (cx, cy - 30 * k), 9 * k)       # gem
    gfx.circle(surface, (255, 180, 190), (cx - 3 * k, cy - 33 * k), 3 * k)


class TournamentEndScene(Scene):
    """Champion screen with trophy, or the round in which the player dropped out."""

    def __init__(self, app: Game, tournament: Tournament) -> None:
        super().__init__(app)
        self.tournament = tournament
        self.time = 0.0
        player = tournament.participants[tournament.player_index]
        self.showcase = Showcase(player.stats, x=250, facing=1, zoom=1.9, y=470)
        self.menu = OptionList([
            MenuOption("Neues Turnier", lambda: start_tournament(app)),
            MenuOption("Hauptmenü", app.go_to_main_menu),
        ])
        rng = random.Random(7)
        self.confetti = [(rng.uniform(0, 960), rng.uniform(-540, 0), rng.uniform(40, 110),
                          rng.uniform(0, math.tau),
                          rng.choice(((240, 200, 60), (236, 64, 86), (80, 160, 240),
                                      (120, 220, 140), (250, 250, 250))))
                         for _ in range(90)]

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key in BACK_KEYS:
            self.app.go_to_main_menu()
        else:
            self.menu.handle_event(event)

    def update(self, dt: float) -> None:
        self.time += dt
        self.showcase.update(dt)

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        t = self.tournament
        self.app.stage.draw(surface, dim=170)
        self.showcase.draw(surface)
        panel = pygame.Rect(470, 70, 450, 380)
        cx = panel.centerx
        won = t.player_won
        draw_panel(surface, panel, accent=GOLD if won else PLAYER_COLORS[0])
        if won:
            self._draw_confetti(surface)
            draw_trophy(surface, (cx, panel.top + 104), 1.0, self.time)
            draw_text(surface, "TURNIERSIEGER!", fonts.large, GOLD, outline=2.5,
                      midtop=(cx, panel.top + 186))
            draw_text(surface, "4 Siege in Folge - der Pokal gehört dir!", fonts.normal, TEXT,
                      midtop=(cx, panel.top + 250))
        else:
            draw_text(surface, "AUSGESCHIEDEN", fonts.large, PLAYER_COLORS[0], outline=2.5,
                      midtop=(cx, panel.top + 20))
            draw_text(surface, "Erreichte Runde", fonts.small, MUTED,
                      midtop=(cx, panel.top + 100))
            draw_text(surface, t.reached(), fonts.medium, GOLD, outline=2,
                      midtop=(cx, panel.top + 120))
            # round progress pips
            for i, name in enumerate(ROUND_NAMES):
                x = cx - 150 + i * 100
                reached = i <= t.round_index
                color = GOLD if reached else (70, 60, 86)
                gfx.circle(surface, color, (x, panel.top + 190), 9)
                draw_text(surface, name, fonts.tiny, TEXT if reached else MUTED,
                          midtop=(x, panel.top + 206))
            opponent = t.opponent()
            if opponent is not None:
                draw_text(surface, f"Besiegt von {opponent.name} ({opponent.stats.name})",
                          fonts.normal, TEXT, midtop=(cx, panel.top + 244))
        self.menu.draw(surface, fonts.medium, panel.bottom - 100, spacing=44, x=cx)
        draw_key_hints(surface, fonts.small, [("Pfeile", "Auswählen"), ("Enter", "Bestätigen")],
                       settings.SCREEN_HEIGHT - 30)

    def _draw_confetti(self, surface: pygame.Surface) -> None:
        for x, y0, speed, phase, color in self.confetti:
            y = (y0 + self.time * speed) % 600 - 40
            wobble = math.sin(self.time * 3 + phase)
            w = 6 * abs(wobble) + 1
            gfx.rect(surface, color, (x + wobble * 10, y, w, 4))
