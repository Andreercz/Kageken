"""Story mode screens: level select, character choice, level result."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import pygame

from src.game import gfx, settings
from src.game.characters import CharacterStats
from src.game.menu import BACK_KEYS, CONFIRM_KEYS, MenuOption, OptionList, dim_surface
from src.game.scene import Scene
from src.game.settings import GameMode
from src.game.ui import (
    GOLD,
    INK,
    MUTED,
    PLAYER_COLORS,
    TEXT,
    draw_key_hints,
    draw_panel,
    draw_text,
)
from src.game.wave_fight import WaveFightScene, WaveResult
from src.story.levels import LEVELS, LevelDef, build_waves, get_level

if TYPE_CHECKING:
    from src.game.game import Game

COLUMNS = 10
TILE, GAP = 74, 12
GRID_LEFT = (settings.SCREEN_WIDTH - (COLUMNS * TILE + (COLUMNS - 1) * GAP)) // 2
GRID_TOP = 108
LOCKED = (52, 46, 62)
LOCK_INK = (110, 100, 124)
ARROW_KEYS = {pygame.K_LEFT: -1, pygame.K_a: -1, pygame.K_RIGHT: 1, pygame.K_d: 1,
              pygame.K_UP: -COLUMNS, pygame.K_w: -COLUMNS,
              pygame.K_DOWN: COLUMNS, pygame.K_s: COLUMNS}
DIFFICULTY_TEXT = {"easy": "Leicht", "medium": "Mittel", "hard": "Schwer"}


# ------------------------------------------------------------------------- flow
def open_story(app: Game, focus: int | None = None) -> None:
    """Show the level select (``focus`` = level to put the cursor on)."""
    app.change_scene(LevelSelectScene(app, focus))


def choose_fighter(app: Game, level: LevelDef) -> None:
    """Character selection (with random card) before a level."""
    from src.game.character_select import CharacterSelectScene

    info = (level.name,
            f"{level.wave_count} Wellen · {level.enemy_count} Gegner",
            f"KI: {DIFFICULTY_TEXT.get(level.ai.value, level.ai.value)}")
    app.change_scene(CharacterSelectScene(
        app, GameMode.PVAI, single=True, heading=f"LEVEL {level.number} - WÄHLE DEINEN KÄMPFER",
        info=info, on_confirm=lambda stats: play_level(app, level, stats),
        on_back=lambda: open_story(app, level.number)))


def play_level(app: Game, level: LevelDef, stats: CharacterStats) -> None:
    """Start the wave fight of a level."""
    app.set_arena(level.arena, remember=False)

    def finished(result: WaveResult) -> None:
        unlocked = False
        if result.won:
            unlocked = app.story.record_win(level.number)
            app.story.save()
        app.change_scene(LevelResultScene(app, level, stats, result, unlocked))

    app.change_scene(WaveFightScene(
        app, stats, build_waves(level), title=f"Level {level.number} - {level.name}",
        on_finish=finished, on_quit=lambda: open_story(app, level.number),
        max_attackers=level.attackers))


# ----------------------------------------------------------------- level select
class LevelSelectScene(Scene):
    """Grid of the 30 levels; locked ones are greyed out with a padlock."""

    def __init__(self, app: Game, focus: int | None = None) -> None:
        super().__init__(app)
        self.progress = app.story
        start = focus if focus is not None else self.progress.unlocked
        self.cursor = max(0, min(len(LEVELS) - 1, start - 1))
        self.time = 0.0
        self.confirm_reset = False
        self.locked_flash = 0.0           # feedback when Enter hits a locked level

    @property
    def level(self) -> LevelDef:
        return LEVELS[self.cursor]

    # ---------------------------------------------------------------- events
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if self.confirm_reset:
            if event.key in CONFIRM_KEYS:
                self.progress.reset()
                self.progress.save()
                self.cursor = 0
                self.confirm_reset = False
            elif event.key in BACK_KEYS:
                self.confirm_reset = False
            return
        if event.key in ARROW_KEYS:
            self.cursor = (self.cursor + ARROW_KEYS[event.key]) % len(LEVELS)
        elif event.key in CONFIRM_KEYS:
            if self.progress.is_unlocked(self.level.number):
                choose_fighter(self.app, self.level)
            else:
                self.locked_flash = 0.6
        elif event.key == pygame.K_r:
            self.confirm_reset = True
        elif event.key in BACK_KEYS:
            self.app.go_to_main_menu()

    def update(self, dt: float) -> None:
        self.time += dt
        self.locked_flash = max(0.0, self.locked_flash - dt)

    # ------------------------------------------------------------------ draw
    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        self.app.stage.draw(surface, dim=165)
        cx = settings.SCREEN_WIDTH // 2
        draw_text(surface, "STORY", fonts.large, GOLD, outline=2.5, midtop=(cx, 8))
        p = self.progress
        draw_text(surface, f"Geschafft: {p.cleared_count} / {len(LEVELS)}", fonts.normal, TEXT,
                  outline=1, topleft=(GRID_LEFT, 70))
        for i, level in enumerate(LEVELS):
            self._draw_tile(surface, level, i == self.cursor)
        self._draw_info(surface)
        draw_key_hints(surface, fonts.small, [("Pfeile", "Level"), ("Enter", "Spielen"),
                                              ("R", "Fortschritt zurücksetzen"),
                                              ("Esc", "Zurück")],
                       settings.SCREEN_HEIGHT - 30)
        if self.confirm_reset:
            self._draw_confirm(surface)

    def tile_rect(self, index: int) -> pygame.Rect:
        row, col = divmod(index, COLUMNS)
        return pygame.Rect(GRID_LEFT + col * (TILE + GAP), GRID_TOP + row * (TILE + GAP),
                           TILE, TILE)

    def _draw_tile(self, surface: pygame.Surface, level: LevelDef, selected: bool) -> None:
        fonts = self.app.fonts
        rect = self.tile_rect(level.number - 1)
        unlocked = self.progress.is_unlocked(level.number)
        cleared = self.progress.is_cleared(level.number)
        if selected:
            lift = 3
            rect = rect.move(0, -lift)
            pulse = 0.65 + 0.35 * math.sin(self.time * 6)
            glow_color = PLAYER_COLORS[0] if not unlocked and self.locked_flash else GOLD
            gfx.rect(surface, tuple(int(c * pulse) for c in glow_color),  # type: ignore[arg-type]
                     rect.inflate(10, 10), border_radius=12)
        gfx.rect(surface, INK, rect.inflate(4, 4), border_radius=10)
        if not unlocked:
            gfx.rect(surface, LOCKED, rect, border_radius=9)
            draw_padlock(surface, rect.centerx, rect.centery + 2, 1.0)
            draw_text(surface, str(level.number), fonts.tiny, LOCK_INK,
                      topleft=(rect.left + 6, rect.top + 4))
            return
        top = (92, 66, 120) if not cleared else (120, 92, 46)
        bottom = (54, 40, 74) if not cleared else (74, 54, 28)
        gfx.rect(surface, bottom, rect, border_radius=9)
        split = rect.height * 0.55
        gfx.rect(surface, top, (rect.left, rect.top, rect.width, split), border_radius=9)
        gfx.rect(surface, top, (rect.left, rect.top + split - 9, rect.width, 9))
        draw_text(surface, str(level.number), fonts.medium, GOLD if cleared else TEXT,
                  outline=2, center=(rect.centerx, rect.centery - 6))
        if cleared:
            draw_text(surface, "GESCHAFFT", fonts.tiny, GOLD, midbottom=(rect.centerx,
                                                                         rect.bottom - 4))
        elif level.number == self.progress.unlocked:
            draw_text(surface, "NEU", fonts.tiny, PLAYER_COLORS[0],
                      midbottom=(rect.centerx, rect.bottom - 4))

    def _draw_info(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        level = self.level
        box = pygame.Rect(GRID_LEFT, 372, settings.SCREEN_WIDTH - 2 * GRID_LEFT, 116)
        unlocked = self.progress.is_unlocked(level.number)
        draw_panel(surface, box, accent=GOLD if unlocked else LOCK_INK)
        draw_text(surface, f"LEVEL {level.number}", fonts.small, MUTED,
                  topleft=(box.left + 20, box.top + 14))
        draw_text(surface, level.name if unlocked else "???", fonts.medium,
                  TEXT if unlocked else LOCK_INK, outline=1.5,
                  topleft=(box.left + 20, box.top + 34))
        if not unlocked:
            text = "Gesperrt - schaffe zuerst Level " f"{self.progress.unlocked}."
            color = PLAYER_COLORS[0] if self.locked_flash else MUTED
            draw_text(surface, text, fonts.normal, color, topleft=(box.left + 20, box.top + 76))
            return
        waves = "  ·  ".join(f"{w.left} links / {w.right} rechts" for w in level.waves)
        draw_text(surface, f"{level.wave_count} Wellen:  {waves}", fonts.small, TEXT,
                  topleft=(box.left + 20, box.top + 76))
        right = box.right - 20
        draw_text(surface, f"{level.enemy_count} Gegner", fonts.menu, GOLD, outline=1,
                  topright=(right, box.top + 14))
        draw_text(surface, f"KI: {DIFFICULTY_TEXT.get(level.ai.value, level.ai.value)}",
                  fonts.small, MUTED, topright=(right, box.top + 50))

    def _draw_confirm(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        dim_surface(surface)
        cx = settings.SCREEN_WIDTH // 2
        box = pygame.Rect(0, 0, 480, 150)
        box.center = (cx, 260)
        draw_panel(surface, box, accent=PLAYER_COLORS[0], alpha=245)
        draw_text(surface, "Fortschritt zurücksetzen?", fonts.menu, TEXT,
                  midtop=(cx, box.top + 22))
        draw_text(surface, "Alle Level außer Level 1 werden wieder gesperrt.", fonts.small,
                  MUTED, midtop=(cx, box.top + 64))
        draw_text(surface, "Enter = Ja, zurücksetzen   ·   Esc = Abbrechen", fonts.small,
                  GOLD, midtop=(cx, box.top + 104))


def draw_padlock(surface: pygame.Surface, x: float, y: float, scale: float) -> None:
    """Small padlock icon centred on (x, y)."""
    k = scale
    gfx.circle(surface, LOCK_INK, (x, y - 8 * k), 10 * k, max(2, round(4 * k)))
    body = pygame.Rect(0, 0, round(28 * k), round(22 * k))
    body.center = (round(x), round(y + 6 * k))
    gfx.rect(surface, LOCKED, (body.left, body.top - 6 * k, body.width, 6 * k))
    gfx.rect(surface, LOCK_INK, body, border_radius=round(4 * k))
    gfx.circle(surface, LOCKED, (x, y + 3 * k), 3.5 * k)
    gfx.rect(surface, LOCKED, (x - 1.5 * k, y + 3 * k, 3 * k, 8 * k))


# ----------------------------------------------------------------- level result
class LevelResultScene(Scene):
    """Shown after a level: victory (next level) or defeat (retry)."""

    def __init__(self, app: Game, level: LevelDef, stats: CharacterStats,
                 result: WaveResult, unlocked: bool) -> None:
        super().__init__(app)
        self.level = level
        self.stats = stats
        self.result = result
        self.unlocked = unlocked
        self.time = 0.0
        options: list[MenuOption] = []
        if result.won and level.number < len(LEVELS):
            options.append(MenuOption("Nächstes Level", self.next_level))
        options += [
            MenuOption("Nochmal versuchen" if not result.won else "Nochmal spielen",
                       self.retry),
            MenuOption("Anderer Kämpfer", lambda: choose_fighter(app, level)),
            MenuOption("Levelauswahl", lambda: open_story(app, level.number)),
        ]
        self.menu = OptionList(options)

    def next_level(self) -> None:
        choose_fighter(self.app, get_level(self.level.number + 1))

    def retry(self) -> None:
        play_level(self.app, self.level, self.stats)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key in BACK_KEYS:
            open_story(self.app, self.level.number)
        else:
            self.menu.handle_event(event)

    def update(self, dt: float) -> None:
        self.time += dt

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        self.app.stage.draw(surface, dim=170)
        cx = settings.SCREEN_WIDTH // 2
        won = self.result.won
        panel = pygame.Rect(0, 0, 520, 420)
        panel.center = (cx, 262)
        draw_panel(surface, panel, accent=GOLD if won else PLAYER_COLORS[0])
        draw_text(surface, f"LEVEL {self.level.number} - {self.level.name}", fonts.small,
                  MUTED, midtop=(cx, panel.top + 16))
        title = "GESCHAFFT!" if won else "NIEDERLAGE"
        draw_text(surface, title, fonts.large, GOLD if won else PLAYER_COLORS[0],
                  outline=2.5, midtop=(cx, panel.top + 40))
        minutes, seconds = divmod(int(self.result.time), 60)
        lines = [f"Zeit: {minutes}:{seconds:02d}",
                 f"Besiegte Gegner: {self.result.defeated} / {self.level.enemy_count}"]
        if won:
            lines.insert(0, f"Restleben: {round(self.result.hp_ratio * 100)} %")
        for i, line in enumerate(lines):
            draw_text(surface, line, fonts.normal, TEXT, midtop=(cx, panel.top + 120 + i * 28))
        if self.unlocked:
            draw_text(surface, f"Level {self.level.number + 1} freigeschaltet!", fonts.menu,
                      GOLD, outline=1.5, midtop=(cx, panel.top + 212))
        elif won and self.level.number == len(LEVELS):
            draw_text(surface, "Die Story ist geschafft!", fonts.menu, GOLD, outline=1.5,
                      midtop=(cx, panel.top + 212))
        self.menu.draw(surface, fonts.medium, panel.top + 262, spacing=38, x=cx)
        draw_key_hints(surface, fonts.small, [("Pfeile", "Auswählen"), ("Enter", "Bestätigen"),
                                              ("Esc", "Levelauswahl")],
                       settings.SCREEN_HEIGHT - 30)
