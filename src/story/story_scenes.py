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
    draw_star,
    draw_text,
)
from src.game.wave_fight import WaveFightScene, WaveResult
from src.story.levels import LEVELS, LevelDef, boss_names, build_waves, get_level
from src.story.stars import Criterion, calculate_stars, criteria, time_limit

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

    info: tuple[str, ...] = (level.name,
                             f"{level.wave_count} Wellen · {level.enemy_count} Gegner",
                             f"KI: {DIFFICULTY_TEXT.get(level.ai.value, level.ai.value)}")
    for name, main in boss_names(level):
        info += (f"{'BOSS' if main else 'Mini-Boss'}: {name}",)
    app.change_scene(CharacterSelectScene(
        app, GameMode.PVAI, single=True, heading=f"LEVEL {level.number} - WÄHLE DEINEN KÄMPFER",
        info=info, on_confirm=lambda stats: play_level(app, level, stats),
        on_back=lambda: open_story(app, level.number)))


def play_level(app: Game, level: LevelDef, stats: CharacterStats) -> None:
    """Start the wave fight of a level."""
    app.set_arena(level.arena, remember=False)

    def finished(result: WaveResult) -> None:
        previous_best = app.story.stars_for(level.number)
        stars = calculate_stars(level, result)
        unlocked = False
        if result.won:
            unlocked = app.story.record_win(level.number, stars)
            app.story.save()
        app.change_scene(LevelResultScene(app, level, stats, result, unlocked,
                                          previous_best=previous_best))

    app.change_scene(WaveFightScene(
        app, stats, build_waves(level), title=f"Level {level.number} - {level.name}",
        on_finish=finished, on_quit=lambda: open_story(app, level.number),
        max_attackers=level.attackers, time_goal=time_limit(level)))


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
        right = settings.SCREEN_WIDTH - GRID_LEFT
        total = f"{p.total_stars} / {3 * len(LEVELS)}"
        label = draw_text(surface, total, fonts.menu, GOLD, outline=1.5, topright=(right, 64))
        draw_star(surface, (label.left - 18, label.centery), 12)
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
            self._draw_boss_tag(surface, level, rect)
            return
        top = (92, 66, 120) if not cleared else (120, 92, 46)
        bottom = (54, 40, 74) if not cleared else (74, 54, 28)
        gfx.rect(surface, bottom, rect, border_radius=9)
        split = rect.height * 0.55
        gfx.rect(surface, top, (rect.left, rect.top, rect.width, split), border_radius=9)
        gfx.rect(surface, top, (rect.left, rect.top + split - 9, rect.width, 9))
        draw_text(surface, str(level.number), fonts.medium, GOLD if cleared else TEXT,
                  outline=2, center=(rect.centerx, rect.centery - 6))
        self._draw_boss_tag(surface, level, rect)
        if cleared:
            earned = self.progress.stars_for(level.number)
            for k in range(3):
                draw_star(surface, (rect.centerx + (k - 1) * 19, rect.bottom - 12), 7.5,
                          filled=k < earned)
        elif level.number == self.progress.unlocked:
            draw_text(surface, "NEU", fonts.tiny, PLAYER_COLORS[0],
                      midbottom=(rect.centerx, rect.bottom - 4))

    def _draw_boss_tag(self, surface: pygame.Surface, level: LevelDef,
                       rect: pygame.Rect) -> None:
        """Small red/orange tag in the top-right corner of boss levels."""
        if not level.bosses:
            return
        main = any(main for _, main in boss_names(level))
        text, color = ("BOSS", (220, 40, 60)) if main else ("MINI", (230, 130, 40))
        tag = pygame.Rect(0, 0, 34 if main else 30, 14)
        tag.topright = (rect.right - 3, rect.top + 3)
        gfx.rect(surface, INK, tag.inflate(2, 2), border_radius=4)
        gfx.rect(surface, color, tag, border_radius=4)
        draw_text(surface, text, self.app.fonts.tiny, (255, 245, 240), center=tag.center)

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
        for name, main in boss_names(level):
            label = f"{'BOSS' if main else 'MINI-BOSS'}: {name}"
            draw_text(surface, label, fonts.normal, (230, 60, 70) if main else (240, 150, 60),
                      outline=1, midtop=(box.centerx + 40, box.top + 38))
        right = box.right - 20
        draw_text(surface, f"{level.enemy_count} Gegner", fonts.menu, GOLD, outline=1,
                  topright=(right, box.top + 14))
        draw_text(surface, f"KI: {DIFFICULTY_TEXT.get(level.ai.value, level.ai.value)}",
                  fonts.small, MUTED, topright=(right, box.top + 50))
        limit_m, limit_s = divmod(int(time_limit(level)), 60)
        draw_text(surface, f"3 Sterne: > 50 % Leben und unter {limit_m}:{limit_s:02d}",
                  fonts.tiny, MUTED, topleft=(box.left + 20, box.top + 96))
        best = self.progress.stars_for(level.number)
        for k in range(3):
            draw_star(surface, (right - 62 + k * 26, box.top + 92), 10, filled=k < best)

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
STAR_DELAY = 0.35        # seconds between the stars popping in
CHECK = (110, 220, 130)
CROSS = (200, 80, 96)


class LevelResultScene(Scene):
    """Shown after a level: stars, star criteria and what to do next."""

    def __init__(self, app: Game, level: LevelDef, stats: CharacterStats,
                 result: WaveResult, unlocked: bool, previous_best: int = 0) -> None:
        super().__init__(app)
        self.level = level
        self.stats = stats
        self.result = result
        self.unlocked = unlocked
        self.criteria: list[Criterion] = criteria(level, result)
        self.stars = sum(c.achieved for c in self.criteria)
        self.new_best = result.won and self.stars > previous_best and previous_best > 0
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

    # ------------------------------------------------------------------ draw
    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        self.app.stage.draw(surface, dim=170)
        cx = settings.SCREEN_WIDTH // 2
        won = self.result.won
        panel = pygame.Rect(0, 0, 540, 476)
        panel.center = (cx, 260)
        draw_panel(surface, panel, accent=GOLD if won else PLAYER_COLORS[0])
        top = panel.top
        draw_text(surface, f"LEVEL {self.level.number} - {self.level.name}", fonts.small,
                  MUTED, midtop=(cx, top + 12))
        title = "GESCHAFFT!" if won else "NIEDERLAGE"
        draw_text(surface, title, fonts.large, GOLD if won else PLAYER_COLORS[0],
                  outline=2.5, midtop=(cx, top + 30))
        self._draw_stars(surface, (cx, top + 132))
        for i, criterion in enumerate(self.criteria):
            self._draw_criterion(surface, criterion, panel.left + 120, top + 182 + i * 26)
        minutes, seconds = divmod(int(self.result.time), 60)
        hp = round(self.result.hp_ratio * 100)
        summary = (f"Leben {hp} %   ·   Zeit {minutes}:{seconds:02d}"
                   f"   ·   Gegner {self.result.defeated} / {self.level.enemy_count}")
        draw_text(surface, summary, fonts.small, MUTED, midtop=(cx, top + 264))
        message = ""
        if self.unlocked:
            message = f"Level {self.level.number + 1} freigeschaltet!"
        elif won and self.level.number == len(LEVELS):
            message = "Die Story ist geschafft!"
        elif self.new_best:
            message = "Neue Bestleistung!"
        if message:
            draw_text(surface, message, fonts.menu, GOLD, outline=1.5,
                      midtop=(cx, top + 288))
        self.menu.draw(surface, fonts.medium, top + 326, spacing=33, x=cx)
        draw_key_hints(surface, fonts.small, [("Pfeile", "Auswählen"), ("Enter", "Bestätigen"),
                                              ("Esc", "Levelauswahl")],
                       settings.SCREEN_HEIGHT - 30)

    def _draw_stars(self, surface: pygame.Surface, center: tuple[float, float]) -> None:
        cx, cy = center
        for k in range(3):
            x = cx + (k - 1) * 82
            y = cy - (10 if k == 1 else 0)
            appear = self.time - 0.3 - k * STAR_DELAY
            earned = k < self.stars
            if not earned or appear <= 0:
                draw_star(surface, (x, y), 30, filled=False)
                continue
            pop = min(1.0, appear / 0.25)
            scale = 1 + 0.45 * math.sin(pop * math.pi)        # grows and settles
            if appear < 0.5:
                from src.game.graphics.effects import glow

                glow(surface, (x, y), 70, (255, 210, 90), int(200 * (1 - appear / 0.5)))
            draw_star(surface, (x, y), 30 * scale, filled=True)

    def _draw_criterion(self, surface: pygame.Surface, criterion: Criterion,
                        x: float, y: float) -> None:
        fonts = self.app.fonts
        color = CHECK if criterion.achieved else CROSS
        gfx.circle(surface, INK, (x, y + 10), 10)
        gfx.circle(surface, color, (x, y + 10), 8)
        if criterion.achieved:
            gfx.lines(surface, INK, False, [(x - 4, y + 10), (x - 1, y + 13), (x + 4, y + 6)],
                      2.5)
        else:
            gfx.line(surface, INK, (x - 3.5, y + 6.5), (x + 3.5, y + 13.5), 2.5)
            gfx.line(surface, INK, (x + 3.5, y + 6.5), (x - 3.5, y + 13.5), 2.5)
        draw_text(surface, criterion.text, fonts.normal,
                  TEXT if criterion.achieved else MUTED, midleft=(x + 20, y + 10))
