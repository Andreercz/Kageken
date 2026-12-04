"""Menus: reusable option list, Kageken logo and the menu scenes.

Scenes in this module:
    * :class:`MainMenuScene`   - mode selection, settings, quit
    * :class:`SettingsScene`   - controls, fullscreen, recording toggle
    * :class:`DifficultyScene` - easy / medium / hard + AI type (Player vs AI only)
    * :class:`ControlsScene`   - change the key bindings of both players
Character selection lives in :mod:`src.game.character_select`.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import TYPE_CHECKING

import pygame

from src.controllers.keyboard_controller import (
    ACTIONS,
    DEFAULT_BINDINGS,
    RESERVED_KEYS,
    KeyBindings,
    key_label,
)
from src.game import gfx, settings
from src.game.scene import Scene
from src.game.settings import AIMode, Difficulty, GameMode
from src.game.ui import (
    GOLD,
    TEXT,
    draw_key_hints,
    draw_panel,
    draw_text,
    slanted,
)

if TYPE_CHECKING:
    from src.game.game import Game

UP_KEYS = (pygame.K_UP, pygame.K_w)
DOWN_KEYS = (pygame.K_DOWN, pygame.K_s)
CONFIRM_KEYS = (pygame.K_RETURN, pygame.K_KP_ENTER)
BACK_KEYS = (pygame.K_ESCAPE, pygame.K_BACKSPACE)

HIGHLIGHT = (236, 64, 86)
NORMAL = (196, 188, 214)
MUTED = (150, 140, 170)

LOGO_FONTS = "impact,arialblack,futura,avenirnextcondensed"
KANJI_FONTS = ("hiraginosans", "hiraginosansgb", "applesdgothicneo",
               "notosanscjkjp", "msgothic", "yugothic", "notosanscjk")
LOGO_KANJI = "影拳"
SHADOW_LAYERS = 14
SHADOW_STEP = 1.5      # logical px between shadow layers


# =============================================================================
# Widgets
# =============================================================================
@dataclass
class MenuOption:
    """One selectable entry."""

    label: str
    action: Callable[[], None]


class OptionList:
    """Vertical list of options navigated with arrow keys and Enter."""

    def __init__(self, options: list[MenuOption]) -> None:
        if not options:
            raise ValueError("OptionList needs at least one option")
        self.options = options
        self.selected = 0

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Handle a key event. Returns True if the event was consumed."""
        if event.type != pygame.KEYDOWN:
            return False
        if event.key in UP_KEYS:
            self.selected = (self.selected - 1) % len(self.options)
            return True
        if event.key in DOWN_KEYS:
            self.selected = (self.selected + 1) % len(self.options)
            return True
        if event.key in CONFIRM_KEYS:
            self.options[self.selected].action()
            return True
        return False

    def draw(self, surface: pygame.Surface, font: gfx.Font, top_y: float,
             spacing: float = 48, x: float | None = None, align: str = "center") -> None:
        """Draw the options; the selected one sits on a slanted highlight bar.

        Args:
            x: Centre (``align="center"``) or left edge (``align="left"``).
        """
        if x is None:
            x = settings.SCREEN_WIDTH / 2
        for i, option in enumerate(self.options):
            active = i == self.selected
            label = font.render(option.label, True, TEXT if active else NORMAL)
            left = x - label.get_width() / 2 if align == "center" else x
            y = top_y + i * spacing
            if active:
                h = label.get_height() + 4
                bar = slanted(left - 22, y - 2, label.get_width() + 48, h, h * 0.4)
                gfx.polygon(surface, (140, 22, 42), bar)
                gfx.line(surface, HIGHLIGHT, bar[3], bar[2], 2)
                gfx.polygon(surface, GOLD, [(left - 14, y + h / 2 - 5), (left - 7, y + h / 2 - 2),
                                            (left - 14, y + h / 2 + 1)])
            gfx.blit(surface, label, (left, y))


def dim_surface(surface: pygame.Surface, alpha: int = 160) -> None:
    """Darken the whole surface (used behind overlays like pause)."""
    gfx.dim(surface, alpha)


# =============================================================================
# Logo
# =============================================================================
class Logo:
    """The Kageken logo: layered shadow letters, a blade slash and a kanji seal."""

    def __init__(self, size: int = 112) -> None:
        self._scale = 0.0
        self.size = size
        self._build()

    def _build(self) -> None:
        """Create fonts for the current resolution and size (again after a resize)."""
        self._scale = gfx.SCALE
        self.k = self.size / 112
        self.font = gfx.Font.system(LOGO_FONTS, self.size)
        self.sub_font = gfx.Font.system(LOGO_FONTS, 22 * self.k)
        self.kanji_font = self._find_kanji_font(40 * self.k)
        self._shadow_layers: list[tuple[int, gfx.Text]] = []
        self._main: gfx.Text | None = None

    @staticmethod
    def _find_kanji_font(size: float) -> gfx.Font | None:
        """Return a font that can render the kanji, or None if there is none."""
        available = set(pygame.font.get_fonts())
        for name in KANJI_FONTS:
            if name not in available:
                continue
            font = gfx.Font.system(name, size, bold=True)
            metrics = font.metrics(LOGO_KANJI)
            if metrics and all(m is not None and m[4] > 0 for m in metrics):
                return font
        return None

    def draw(self, surface: pygame.Surface, center_x: int, top: int,
             time: float, size: int | None = None) -> None:
        """Draw the logo; ``time`` animates the drifting shadow."""
        if size is not None and size != self.size:
            self.size = size
            self._build()
        if self._scale != gfx.SCALE:
            self._build()
        k = self.k
        text = settings.GAME_TITLE.upper()
        drift = math.sin(time * 1.6) * 3

        # Shadow layers: the "Schatten" trailing behind the letters.
        if not self._shadow_layers:
            for i in range(SHADOW_LAYERS, 0, -1):
                shade = 10 + i * 3
                self._shadow_layers.append(
                    (i, self.font.render(text, True, (shade, shade // 2, shade + 14))))
            self._main = self.font.render(text, True, (232, 226, 240))
        for i, layer in self._shadow_layers:
            offset = i * SHADOW_STEP * k
            gfx.blit(surface, layer, (center_x - layer.width / 2 + offset + drift,
                                      top + offset))

        main = self._main
        assert main is not None
        rect = main.get_rect(midtop=(center_x, top))
        gfx.blit(surface, main, rect)

        # Red blade slash through the lower part of the letters.
        y = rect.top + int(rect.height * 0.62)
        start = (rect.left - 30 * k, y + 10 * k)
        end = (rect.right + 30 * k, y - 10 * k)
        gfx.line(surface, (200, 30, 50), start, end, 5 * k)
        gfx.line(surface, (255, 120, 120), start, end, 1)

        subtitle = self.sub_font.render("S C H A T T E N F A U S T", True, MUTED)
        gfx.blit(surface, subtitle, subtitle.get_rect(midtop=(center_x, rect.bottom + 6)))

        if self.kanji_font is not None:
            self._draw_seal(surface, (int(rect.right + 34 * k), int(rect.top + 18 * k)))

    def _draw_seal(self, surface: pygame.Surface, center: tuple[int, int]) -> None:
        """Red hanko-style stamp with the kanji written vertically."""
        assert self.kanji_font is not None
        glyphs = [self.kanji_font.render(c, True, (250, 235, 230)) for c in LOGO_KANJI]
        w = max(g.get_width() for g in glyphs) + 14
        h = sum(g.get_height() for g in glyphs) + 10
        box = pygame.Rect(0, 0, w, h)
        box.midtop = center
        gfx.rect(surface, (170, 25, 40), box, border_radius=6)
        gfx.rect(surface, (230, 90, 100), box, 2, border_radius=6)
        y = box.top + 5
        for glyph in glyphs:
            gfx.blit(surface, glyph, glyph.get_rect(midtop=(box.centerx, y)))
            y += glyph.get_height()


# =============================================================================
# Scenes
# =============================================================================
class MenuScene(Scene):
    """Common background and option list for simple menu screens."""

    def __init__(self, app: Game, options: list[MenuOption]) -> None:
        super().__init__(app)
        self.menu = OptionList(options)
        self.time = 0.0

    def on_back(self) -> None:
        """Called on ESC / Backspace. Default: do nothing."""

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key in BACK_KEYS:
            self.on_back()
        else:
            self.menu.handle_event(event)

    def update(self, dt: float) -> None:
        self.time += dt

    def draw_background(self, surface: pygame.Surface, dim: int = 120) -> None:
        self.app.stage.draw(surface, dim=dim)

    def draw_hints(self, surface: pygame.Surface, back: bool = True) -> None:
        hints = [("Pfeile", "Auswählen"), ("Enter", "Bestätigen")]
        if back:
            hints.append(("Esc", "Zurück"))
        hints.append(("F11", "Vollbild"))
        draw_key_hints(surface, self.app.fonts.small, hints, settings.SCREEN_HEIGHT - 30)


_side_shade: dict[float, pygame.Surface] = {}


def draw_side_shade(surface: pygame.Surface, width: int = 470) -> None:
    """Dark gradient from the left edge, behind the main menu column."""
    image = _side_shade.get(gfx.SCALE)
    if image is None:
        image = gfx.surface((width, settings.SCREEN_HEIGHT), alpha=True)
        for x in range(width):
            alpha = int(215 * (1 - x / width) ** 1.3)
            gfx.rect(image, (8, 5, 14, alpha), (x, 0, 1, settings.SCREEN_HEIGHT))
        _side_shade.clear()
        _side_shade[gfx.SCALE] = image
    gfx.blit(surface, image, (0, 0))


class MainMenuScene(MenuScene):
    """Title screen: logo and menu on the left, a rotating character showcase on the right."""

    SHOWCASE_TIME = 4.5      # seconds per character
    DESCRIPTIONS = {
        "Story": "30 Level, Gegnerwellen von beiden Seiten und Bosse.",
        "Spieler vs Spieler": "Zwei Spieler an einer Tastatur - Best of 3.",
        "Spieler vs KI": "Kämpfe gegen die Schatten-KI in drei Schwierigkeitsstufen.",
        "Turnier": "16 Kämpfer, K.-o.-System - hol dir den Pokal!",
        "Einstellungen": "Steuerung anpassen, Vollbild, KI-Training.",
        "Beenden": "Bis zum nächsten Kampf!",
    }

    def __init__(self, app: Game) -> None:
        from src.game.characters import ROSTER
        from src.game.graphics.showcase import Showcase

        super().__init__(app, [
            MenuOption("Story", self._start_story),
            MenuOption("Spieler vs Spieler", self._start_pvp),
            MenuOption("Spieler vs KI", self._start_pvai),
            MenuOption("Turnier", self._start_tournament),
            MenuOption("Einstellungen", self._show_settings),
            MenuOption("Beenden", app.quit),
        ])
        self.logo = Logo()
        self.model_status = self._model_status()
        self.roster = ROSTER
        self.showcase_index = 0
        self.showcase = Showcase(ROSTER[0], x=730, facing=-1, zoom=2.0)

    @staticmethod
    def _model_status() -> str:
        from src.ai.model_policy import load_bundle  # loads lazily, cached

        bundle, reason = load_bundle()
        if bundle is None:
            return f"Schatten-KI: {reason}"
        return f"Schatten-KI: Modell bereit ({bundle.trained_at[:10]})"

    def _start_pvp(self) -> None:
        from src.game.character_select import CharacterSelectScene

        self.app.change_scene(CharacterSelectScene(self.app, GameMode.PVP))

    def _start_story(self) -> None:
        from src.story.story_scenes import open_story

        open_story(self.app)

    def _start_tournament(self) -> None:
        from src.modes.tournament_scenes import start_tournament

        start_tournament(self.app)

    def _start_pvai(self) -> None:
        self.app.change_scene(DifficultyScene(self.app))

    def _show_settings(self) -> None:
        self.app.change_scene(SettingsScene(self.app))

    def update(self, dt: float) -> None:
        super().update(dt)
        index = int(self.time / self.SHOWCASE_TIME) % len(self.roster)
        if index != self.showcase_index:
            self.showcase_index = index
            self.showcase.set_character(self.roster[index])
        self.showcase.update(dt)

    def _description(self) -> str:
        option = self.menu.options[self.menu.selected]
        return self.DESCRIPTIONS.get(option.label, "")

    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        self.app.stage.draw(surface)
        self._draw_showcase(surface)
        draw_side_shade(surface)
        self.logo.draw(surface, 232, 26, self.time, size=92)
        self.menu.draw(surface, fonts.menu, 192, spacing=34, x=70, align="left")
        draw_text(surface, self._description(), fonts.small, MUTED,
                  topleft=(48, 192 + 34 * len(self.menu.options) + 8))
        draw_text(surface, f"{self.model_status}   ·   v{settings.GAME_VERSION}", fonts.tiny,
                  (120, 110, 140), bottomleft=(48, settings.SCREEN_HEIGHT - 44))
        self.draw_hints(surface, back=False)

    def _draw_showcase(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        stats = self.showcase.stats
        phase = (self.time % self.SHOWCASE_TIME) / self.SHOWCASE_TIME
        self.showcase.draw(surface)
        # Name card, sliding in at the start of each character
        slide = max(0.0, 1 - phase * 8) ** 2 * 60
        right = settings.SCREEN_WIDTH - 36 + slide
        draw_text(surface, stats.name.upper(), fonts.large, TEXT, outline=2.5,
                  topright=(right, 96))
        draw_text(surface, stats.title, fonts.normal, stats.accent_color, outline=1.5,
                  topright=(right, 160))
        draw_text(surface, f"Spezial: {stats.special.name}", fonts.small, MUTED, outline=1,
                  topright=(right, 186))
        # Progress pips for the rotation
        for i in range(len(self.roster)):
            x = settings.SCREEN_WIDTH - 36 - (len(self.roster) - 1 - i) * 14
            active = i == self.showcase_index
            color = TEXT if active else (90, 80, 110)
            gfx.circle(surface, color, (x, 214), 3.5 if active else 2.5)


class DifficultyScene(MenuScene):
    """Player vs AI setup: difficulty and which AI controls the opponent."""

    HINTS = {
        0: ("Reagiert langsam und macht oft Fehler.", "Ideal zum Üben."),
        1: ("Ausgewogene Reaktionszeit,", "gelegentliche Fehler."),
        2: ("Schnelle Reaktionen, kaum Fehler.", "Nur für Profis."),
        3: ("Automatisch: trainiertes Modell, sonst Regel-KI.",
            "Enter oder Links/Rechts wechselt."),
    }

    def __init__(self, app: Game) -> None:
        self.ai_option = MenuOption("", self._toggle_ai_mode)
        options = [
            MenuOption(d.label, partial(self._choose, d)) for d in Difficulty
        ]
        options += [self.ai_option, MenuOption("Zurück", self.on_back)]
        super().__init__(app, options)
        self.menu.selected = 1  # medium
        self._refresh_label()

    def _refresh_label(self) -> None:
        self.ai_option.label = f"KI-Gegner: {self.app.options.ai_mode.label}"

    def _toggle_ai_mode(self) -> None:
        options = self.app.options
        options.ai_mode = AIMode.RULES if options.ai_mode == AIMode.AUTO else AIMode.AUTO
        options.save()
        self._refresh_label()

    def handle_event(self, event: pygame.event.Event) -> None:
        on_ai_row = self.menu.options[self.menu.selected] is self.ai_option
        if on_ai_row and event.type == pygame.KEYDOWN and event.key in LEFT_RIGHT_KEYS:
            self._toggle_ai_mode()
            return
        super().handle_event(event)

    def _choose(self, difficulty: Difficulty) -> None:
        from src.game.character_select import CharacterSelectScene

        self.app.change_scene(
            CharacterSelectScene(self.app, GameMode.PVAI, difficulty)
        )

    def on_back(self) -> None:
        self.app.go_to_main_menu()

    def draw(self, surface: pygame.Surface) -> None:
        self.draw_background(surface, 150)
        fonts = self.app.fonts
        panel = pygame.Rect(0, 0, 460, 400)
        panel.center = (settings.SCREEN_WIDTH // 2, 262)
        draw_panel(surface, panel, accent=GOLD)
        draw_text(surface, "SPIELER VS KI", fonts.large, GOLD, outline=2,
                  midtop=(panel.centerx, panel.top + 10))
        draw_text(surface, "Schwierigkeit und Gegner wählen", fonts.small, MUTED,
                  midtop=(panel.centerx, panel.top + 74))
        self.menu.draw(surface, fonts.medium, panel.top + 104, spacing=44)
        for i, line in enumerate(self.HINTS.get(self.menu.selected, ())):
            draw_text(surface, line, fonts.small, MUTED,
                      midtop=(panel.centerx, panel.bottom - 50 + i * 20))
        self.draw_hints(surface)


class SettingsScene(MenuScene):
    """Options: key bindings, fullscreen and fight recording."""

    DESCRIPTIONS = {
        0: "Lege jede Aktion beider Spieler auf eine eigene Taste.",
        1: "Auch jederzeit mit F11 oder Cmd/Alt + Enter.",
        2: "Speichert deine Kämpfe als Trainingsdaten für die Schatten-KI.",
        3: "",
    }

    def __init__(self, app: Game) -> None:
        self.fullscreen_option = MenuOption("", self._toggle_fullscreen)
        self.record_option = MenuOption("", self._toggle_recording)
        super().__init__(app, [
            MenuOption("Steuerung anpassen", self._show_controls),
            self.fullscreen_option,
            self.record_option,
            MenuOption("Zurück", self.on_back),
        ])
        self._refresh_labels()

    def _refresh_labels(self) -> None:
        options = self.app.options
        self.fullscreen_option.label = f"Vollbild: {'AN' if options.fullscreen else 'AUS'}"
        state = "AN" if options.record_fights else "AUS"
        self.record_option.label = f"KI-Training aufzeichnen: {state}"

    def _toggle_fullscreen(self) -> None:
        self.app.toggle_fullscreen()
        self._refresh_labels()

    def _toggle_recording(self) -> None:
        self.app.options.record_fights = not self.app.options.record_fights
        self.app.options.save()
        self._refresh_labels()

    def _show_controls(self) -> None:
        self.app.change_scene(ControlsScene(self.app))

    def on_back(self) -> None:
        self.app.go_to_main_menu()

    def update(self, dt: float) -> None:
        super().update(dt)
        self._refresh_labels()   # fullscreen can also change via F11

    def draw(self, surface: pygame.Surface) -> None:
        self.draw_background(surface, 150)
        fonts = self.app.fonts
        panel = pygame.Rect(0, 0, 480, 330)
        panel.center = (settings.SCREEN_WIDTH // 2, 262)
        draw_panel(surface, panel, accent=GOLD)
        draw_text(surface, "EINSTELLUNGEN", fonts.large, GOLD, outline=2,
                  midtop=(panel.centerx, panel.top + 10))
        self.menu.draw(surface, fonts.medium, panel.top + 96, spacing=46)
        draw_text(surface, self.DESCRIPTIONS.get(self.menu.selected, ""), fonts.small, MUTED,
                  midtop=(panel.centerx, panel.bottom - 36))
        self.draw_hints(surface)


LEFT_RIGHT_KEYS = (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_a, pygame.K_d)


class ControlsScene(MenuScene):
    """Key binding editor: a table of actions x players.

    Arrow keys move the cursor, Enter starts listening, the next key pressed
    becomes the new binding. A key that is already in use swaps places with
    the old key, so every action always keeps exactly one key.
    """

    RESET_ROW = len(ACTIONS)
    BACK_ROW = len(ACTIONS) + 1

    def __init__(self, app: Game) -> None:
        super().__init__(app, [MenuOption("Zurück", self.on_back)])
        self.row = 0
        self.col = 0
        self.waiting = False
        self.message = ""
        self.message_time = 0.0

    # ----------------------------------------------------------------- data
    @property
    def bindings(self) -> list[KeyBindings]:
        return self.app.key_bindings()

    def _store(self, bindings: list[KeyBindings]) -> None:
        self.app.options.key_bindings = [b.to_dict() for b in bindings]
        self.app.options.save()

    def assign(self, player: int, action: str, key: int) -> None:
        """Give ``action`` of ``player`` the ``key``; swap with any action using it."""
        bindings = self.bindings
        old_key = getattr(bindings[player], action)
        self._say("")
        for other_player, other in enumerate(bindings):
            used_by = other.action_for(key)
            if used_by is None or (other_player == player and used_by == action):
                continue
            bindings[other_player] = other.with_key(used_by, old_key)
            self._say(f"Getauscht mit „{ACTION_LABELS[used_by]}“ von Spieler {other_player + 1}")
        bindings[player] = bindings[player].with_key(action, key)
        self._store(bindings)

    def reset(self) -> None:
        self._store(list(DEFAULT_BINDINGS))
        self._say("Standardbelegung wiederhergestellt")

    def _say(self, text: str) -> None:
        self.message = text
        self.message_time = self.time

    # --------------------------------------------------------------- events
    def on_back(self) -> None:
        self.app.change_scene(SettingsScene(self.app))

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if self.waiting:
            self._capture(event.key)
            return
        rows = len(ACTIONS) + 2
        if event.key in UP_KEYS:
            self.row = (self.row - 1) % rows
        elif event.key in DOWN_KEYS:
            self.row = (self.row + 1) % rows
        elif event.key in LEFT_RIGHT_KEYS:
            self.col = 1 - self.col
        elif event.key in CONFIRM_KEYS:
            if self.row == self.RESET_ROW:
                self.reset()
            elif self.row == self.BACK_ROW:
                self.on_back()
            else:
                self.waiting = True
                self._say("")
        elif event.key in BACK_KEYS:
            self.on_back()

    def _capture(self, key: int) -> None:
        if key == pygame.K_ESCAPE:
            self.waiting = False
            self._say("Abgebrochen")
            return
        if key in RESERVED_KEYS:
            self._say(f"{key_label(key)} ist reserviert - bitte eine andere Taste")
            return
        self.waiting = False
        self.assign(self.col, ACTIONS[self.row][0], key)

    # ----------------------------------------------------------------- draw
    def draw(self, surface: pygame.Surface) -> None:
        from src.game.ui import PLAYER_COLORS

        self.draw_background(surface, 150)
        fonts = self.app.fonts
        draw_text(surface, "STEUERUNG ANPASSEN", fonts.large, GOLD, outline=2,
                  midtop=(settings.SCREEN_WIDTH // 2, 4))
        panel = pygame.Rect(150, 76, 660, 372)
        draw_panel(surface, panel, accent=GOLD)
        columns = (panel.left + 34, panel.left + 330, panel.left + 500)
        header_y = panel.top + 14
        draw_text(surface, "AKTION", fonts.label, MUTED, topleft=(columns[0], header_y))
        for col, color in enumerate(PLAYER_COLORS, start=1):
            draw_text(surface, f"SPIELER {col}", fonts.label, color,
                      midtop=(columns[col] + 40, header_y))
        bindings = self.bindings
        y = header_y + 30
        for row, (action, label) in enumerate(ACTIONS):
            if row % 2 == 0:
                gfx.rect(surface, (34, 27, 46), (panel.left + 16, y - 4, panel.width - 32, 28),
                         border_radius=5)
            draw_text(surface, label, fonts.normal, TEXT, topleft=(columns[0], y))
            for col in (0, 1):
                selected = row == self.row and col == self.col
                text = key_label(getattr(bindings[col], action))
                if selected and self.waiting:
                    text = "Taste drücken …"
                self._key_cap(surface, text, columns[col + 1] + 40, y + 10, selected,
                              PLAYER_COLORS[col])
            y += 29
        draw_text(surface, "Blocken: Richtung weg vom Gegner halten", fonts.small, MUTED,
                  topleft=(columns[0], y + 2))
        y += 30
        for row, label in ((self.RESET_ROW, "Standard wiederherstellen"),
                           (self.BACK_ROW, "Zurück")):
            active = self.row == row
            image = fonts.menu.render(label, True, TEXT if active else NORMAL)
            rect = image.get_rect(midtop=(panel.centerx, y))
            if active:
                h = rect.height + 4
                bar = slanted(rect.left - 22, rect.top - 2, rect.width + 44, h, h * 0.4)
                gfx.polygon(surface, (140, 22, 42), bar)
                gfx.line(surface, HIGHLIGHT, bar[3], bar[2], 2)
            gfx.blit(surface, image, rect)
            y += 34
        if self.message and self.time - self.message_time < 3.5:
            draw_text(surface, self.message, fonts.small, GOLD, outline=1,
                      midtop=(settings.SCREEN_WIDTH // 2, panel.bottom + 8))
        hints = [("Pfeile", "Wählen"), ("Enter", "Taste ändern"), ("Esc", "Zurück")]
        if self.waiting:
            hints = [("Taste", "Neue Belegung"), ("Esc", "Abbrechen")]
        draw_key_hints(surface, fonts.small, hints, settings.SCREEN_HEIGHT - 30)

    def _key_cap(self, surface: pygame.Surface, text: str, cx: float, cy: float,
                 selected: bool = False, color: tuple[int, int, int] = GOLD) -> None:
        fonts = self.app.fonts
        label = fonts.normal.render(text, True, TEXT)
        cap = pygame.Rect(0, 0, max(34, label.get_width() + 18), 24)
        cap.center = (int(cx), int(cy))
        if selected:
            pulse = 0.5 + 0.5 * math.sin(self.time * 8) if self.waiting else 1.0
            ring = cap.inflate(8, 6)
            gfx.rect(surface, tuple(int(c * (0.55 + 0.45 * pulse)) for c in color), ring,
                     2, border_radius=7)
        gfx.rect(surface, (64, 50, 86) if selected else (52, 42, 70), cap, border_radius=5)
        gfx.rect(surface, (120, 106, 150), cap, 1, border_radius=5)
        gfx.blit(surface, label, label.get_rect(center=cap.center))


ACTION_LABELS = dict(ACTIONS)
