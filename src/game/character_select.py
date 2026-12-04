"""Character selection screen.

Player 1 chooses first, then player 2 (or the CPU opponent in Player vs AI).
Controls: Left/Right (or A/D) to move, Enter to confirm, ESC to go back.

The last card "?" picks a random fighter: the cursor races over the cards,
slows down and stops on the result (a small roulette animation).

With ``single=True`` only player 1 picks; the scene then hands the chosen
fighter to ``on_confirm`` (used by the tournament and the story mode).
"""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

import pygame

from src.ai.data_logger import DataLogger
from src.ai.model_policy import load_policy
from src.controllers.ai_controller import AIController, Policy, RuleBasedPolicy
from src.controllers.base import Controller
from src.controllers.keyboard_controller import (
    KeyboardController,
)
from src.game import gfx, settings
from src.game.characters import ROSTER, CharacterStats
from src.game.fight_scene import FightScene
from src.game.fighter import Fighter
from src.game.graphics.fighter_renderer import render_portrait
from src.game.graphics.showcase import Showcase
from src.game.menu import BACK_KEYS, CONFIRM_KEYS
from src.game.scene import Scene
from src.game.settings import AIMode, Difficulty, GameMode
from src.game.ui import (
    GOLD,
    INK,
    MUTED,
    PLAYER_COLORS,
    TEXT,
    draw_banner,
    draw_center_text,
    draw_key_hints,
    draw_panel,
    draw_text,
    slanted,
    wrap_text,
)

if TYPE_CHECKING:
    from src.game.game import Game

P1_COLOR, P2_COLOR = PLAYER_COLORS
CARD_W = 72
CARD_H = 92
CARD_GAP = 8
CARD_TOP = 392
SIDE_PANELS = (pygame.Rect(16, 70, 296, 306), pygame.Rect(648, 70, 296, 306))
SHOWCASE_ZOOM = 1.45
SHOWCASE_FEET = 368
READY_DELAY = 0.8
KO_RED = (236, 64, 86)
RANDOM_INDEX = len(ROSTER)          # the "?" card behind the last fighter
CARD_COUNT = len(ROSTER) + 1
ROLL_TIME = 1.1                     # seconds the random roulette spins
ROLL_STEP_FAST, ROLL_STEP_SLOW = 0.035, 0.2

STAT_FIELDS: list[tuple[str, Callable[[CharacterStats], float]]] = [
    ("Leben", lambda c: c.max_hp),
    ("Schaden", lambda c: c.damage_mult),
    ("Tempo", lambda c: c.walk_speed),
    ("Sprung", lambda c: c.jump_power),
]


def stat_ratio(character: CharacterStats,
               getter: Callable[[CharacterStats], float]) -> float:
    """Relative value 0.25..1.0 of a stat compared with the whole roster."""
    values = [getter(c) for c in ROSTER]
    low, high = min(values), max(values)
    if high == low:
        return 1.0
    return 0.25 + 0.75 * (getter(character) - low) / (high - low)



def _portrait_fighter(stats: CharacterStats) -> Fighter:
    """A neutral, right-facing fighter used to render a card portrait."""
    return Fighter(stats, x=0, facing=1)


class CharacterSelectScene(Scene):
    """Pick fighters for player 1 and player 2 / CPU."""

    def __init__(self, app: Game, mode: GameMode,
                 difficulty: Difficulty | None = None, *, single: bool = False,
                 heading: str = "WÄHLE DEINEN KÄMPFER", info: tuple[str, ...] = (),
                 on_confirm: Callable[[CharacterStats], None] | None = None,
                 on_back: Callable[[], None] | None = None,
                 rng: random.Random | None = None) -> None:
        """Create the screen.

        Args:
            single: Only player 1 chooses (tournament / story).
            heading: Title text.
            info: Lines shown in the right panel in single mode.
            on_confirm: Called with the chosen fighter (single mode).
            on_back: Called on ESC instead of the default navigation.
            rng: Random source for the "?" card (tests pass a seeded one).
        """
        super().__init__(app)
        self.mode = mode
        self.difficulty = difficulty or Difficulty.MEDIUM
        self.single = single
        self.heading = heading
        self.info = info
        self.on_confirm = on_confirm
        self.on_back = on_back
        self.rng = rng or random.Random()
        self.cursors = [0, 1]
        self.picking = 0            # 0 = player 1, 1 = player 2, 2 = done
        self.ready_timer = 0.0
        self.time = 0.0
        # random roulette: (player, elapsed, time of next step, final index)
        self.rolling: tuple[int, float, float, int] | None = None
        self.previews = [
            Showcase(ROSTER[0], x=SIDE_PANELS[0].centerx, facing=1, zoom=SHOWCASE_ZOOM,
                     y=SHOWCASE_FEET),
            Showcase(ROSTER[1], x=SIDE_PANELS[1].centerx, facing=-1, zoom=SHOWCASE_ZOOM,
                     y=SHOWCASE_FEET),
        ]

    # ---------------------------------------------------------------- helpers
    @property
    def p2_name(self) -> str:
        return "CPU" if self.mode == GameMode.PVAI else "Spieler 2"

    @property
    def players(self) -> int:
        """How many fighters are picked on this screen."""
        return 1 if self.single else 2

    @property
    def done(self) -> bool:
        return self.picking >= self.players

    def on_random(self, player: int) -> bool:
        """The player's cursor rests on the "?" card."""
        return self.cursors[player] == RANDOM_INDEX

    def chosen(self, player: int) -> CharacterStats:
        index = self.cursors[player]
        return ROSTER[index if index < len(ROSTER) else 0]

    def _sync_previews(self) -> None:
        for player in (0, 1):
            self.previews[player].set_character(self.chosen(player))

    # ------------------------------------------------------------- random card
    def start_roll(self, player: int) -> None:
        """Start the roulette for ``player``; the result is decided right away."""
        target = self.rng.randrange(len(ROSTER))
        self.rolling = (player, 0.0, 0.0, target)

    def _update_roll(self, dt: float) -> None:
        assert self.rolling is not None
        player, elapsed, next_step, target = self.rolling
        elapsed += dt
        if elapsed >= ROLL_TIME:
            self.cursors[player] = target
            self.rolling = None
            self._sync_previews()
            self.picking += 1
            return
        if elapsed >= next_step:   # jump to the next card, slower and slower
            self.cursors[player] = (self.cursors[player] + 1) % len(ROSTER)
            self._sync_previews()
            progress = elapsed / ROLL_TIME
            delay = ROLL_STEP_FAST + (ROLL_STEP_SLOW - ROLL_STEP_FAST) * progress ** 2
            next_step = elapsed + delay
        self.rolling = (player, elapsed, next_step, target)

    # ----------------------------------------------------------------- events
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN or self.done or self.rolling is not None:
            return
        if event.key in (pygame.K_LEFT, pygame.K_a):
            self._move(-1)
        elif event.key in (pygame.K_RIGHT, pygame.K_d):
            self._move(1)
        elif event.key in CONFIRM_KEYS:
            if self.on_random(self.picking):
                self.start_roll(self.picking)
            else:
                self.picking += 1
        elif event.key in BACK_KEYS:
            self._back()

    def _move(self, step: int) -> None:
        player = self.picking
        self.cursors[player] = (self.cursors[player] + step) % CARD_COUNT
        self._sync_previews()

    def _back(self) -> None:
        if self.on_back is not None and self.picking == 0:
            self.on_back()
        elif self.picking == 1:
            self.picking = 0
        elif self.mode == GameMode.PVAI:
            from src.game.menu import DifficultyScene

            self.app.change_scene(DifficultyScene(self.app))
        else:
            self.app.go_to_main_menu()

    def update(self, dt: float) -> None:
        self.time += dt
        for preview in self.previews:  # idle animation (breathing, scarf, ...)
            preview.update(dt)
        if self.rolling is not None:
            self._update_roll(dt)
        elif self.done:
            self.ready_timer += dt
            if self.ready_timer >= READY_DELAY:
                self.ready_timer = 0.0
                if self.single:
                    if self.on_confirm is not None:
                        self.on_confirm(self.chosen(0))
                else:
                    self._choose_arena()

    def _choose_arena(self) -> None:
        """Both fighters are locked in: continue with the map selection."""
        from src.game.map_select import MapSelectScene

        self.app.change_scene(MapSelectScene(
            self.app, (self.chosen(0), self.chosen(1)),
            on_choose=self._start_fight, on_back=self._reopen))

    def _reopen(self) -> None:
        """Back from the map selection: player 2 may choose again."""
        self.picking = 1
        self.ready_timer = 0.0
        self.app.change_scene(self)

    def _start_fight(self, arena: int | None = None) -> None:
        if arena is not None:
            self.app.set_arena(arena)
        controller2: Controller
        if self.mode == GameMode.PVAI:
            policy: Policy
            if self.app.options.ai_mode == AIMode.RULES:
                policy, description = RuleBasedPolicy(), "Regel-KI (im Menü gewählt)"
            else:
                policy, description = load_policy()
            print(f"[Kageken] Gegner: {description}")
            controller2 = AIController(self.difficulty, policy=policy)
            kind = "Schatten-KI" if policy.name == "model" else "Regel-KI"
            label = f"CPU - {self.difficulty.label} - {kind}"
        else:
            controller2 = KeyboardController(self.app.key_bindings()[1])
            label = ""
        logger = None
        if self.app.options.record_fights:
            # Only humans are recorded: both in PvP, player 1 vs the AI.
            slots = (1, 2) if self.mode == GameMode.PVP else (1,)
            logger = DataLogger(mode=self.mode.value, recorded_slots=slots)
        self.app.change_scene(FightScene(
            self.app,
            self.chosen(0),
            self.chosen(1),
            KeyboardController(self.app.key_bindings()[0]),
            controller2,
            on_exit=self.app.go_to_main_menu,
            p2_label=label,
            logger=logger,
        ))

    # ------------------------------------------------------------------- draw
    def draw(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        self.app.stage.draw(surface, dim=95)

        draw_text(surface, self.heading, fonts.medium, GOLD, outline=2,
                  midtop=(settings.SCREEN_WIDTH // 2, 8))
        if self.rolling is not None:
            prompt, color = "Zufall …", GOLD
        elif self.picking == 0:
            prompt, color = "Wähle deinen Kämpfer" if self.single else "Spieler 1 wählt", P1_COLOR
        elif self.picking == 1:
            prompt, color = f"{self.p2_name} wählen", P2_COLOR
        else:
            prompt, color = "Bereit zum Kampf!", GOLD
        draw_text(surface, prompt, fonts.normal, color, outline=1.5,
                  midtop=(settings.SCREEN_WIDTH // 2, 42))

        for player in (0, 1):
            self._draw_side(surface, player)
        self._draw_versus(surface)
        self._draw_cards(surface)
        if self.done:
            draw_banner(surface, 222, 70)
            draw_center_text(surface, "BEREIT!" if self.single else "KAMPF!", fonts.large,
                             KO_RED, 190)
        draw_key_hints(surface, fonts.small, [("Links / Rechts", "Wählen"),
                                              ("Enter", "Bestätigen"), ("Esc", "Zurück")],
                       settings.SCREEN_HEIGHT - 26)

    # --- side panels with the big figures -------------------------------------
    def _draw_side(self, surface: pygame.Surface, player: int) -> None:
        fonts = self.app.fonts
        panel = SIDE_PANELS[player]
        color = PLAYER_COLORS[player]
        hidden_p2 = player == 1 and (self.picking == 0 or self.single)
        unknown = hidden_p2 or (self.on_random(player) and self.rolling is None)
        draw_panel(surface, panel, accent=color, alpha=180)
        preview = self.previews[player]
        preview.draw(surface, silhouette=unknown)

        right = player == 1
        x = panel.right - 16 if right else panel.left + 16
        tag = "SPIELER 1" if player == 0 else self.p2_name.upper()
        if self.single and player == 1:
            tag = "GEGNER"
        if self.picking > player:
            tag += "  ·  BESTÄTIGT"
        anchor: dict[str, Any] = {"topright" if right else "topleft": (x, panel.top + 10)}
        draw_text(surface, tag, fonts.label, color, **anchor)
        if unknown:
            draw_text(surface, "?", fonts.huge, (110, 96, 140), outline=3,
                      center=(panel.centerx, panel.centery + 10))
            if not hidden_p2:
                anchor = {"topright" if right else "topleft": (x, panel.top + 28)}
                draw_text(surface, "ZUFALL", fonts.large, GOLD, outline=2.5, **anchor)
            return
        stats = preview.stats
        anchor = {"topright" if right else "topleft": (x, panel.top + 28)}
        name_rect = draw_text(surface, stats.name.upper(), fonts.large, TEXT, outline=2.5,
                              **anchor)
        anchor = {"topright" if right else "topleft": (x, name_rect.bottom - 8)}
        draw_text(surface, stats.title, fonts.small, stats.accent_color, outline=1, **anchor)


    # --- versus column: stat comparison and specials ---------------------------
    def _draw_versus(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        cx = settings.SCREEN_WIDTH // 2
        p2_known = self.picking >= 1 and not self.single
        draw_text(surface, "VS", fonts.large, GOLD, outline=3, midtop=(cx, 62))
        rolling = self.rolling is not None
        hidden = [self.on_random(0) and not rolling,
                  not p2_known or (self.on_random(1) and not rolling)]

        y = 136
        for label_text, getter in STAT_FIELDS:
            draw_text(surface, label_text.upper(), fonts.tiny, MUTED, midtop=(cx, y))
            for player in (0, 1):
                if hidden[player]:
                    continue
                stats = self.chosen(player)
                ratio = stat_ratio(stats, getter)
                length = 128 * ratio
                bar_y = y + 16
                gfx.polygon(surface, (40, 32, 54), slanted(cx - 140 if player == 0 else cx + 12,
                                                           bar_y, 128, 9, 4))
                if player == 0:
                    pts = slanted(cx - 12 - length, bar_y, length, 9, 4)
                else:
                    pts = slanted(cx + 12, bar_y, length, 9, 4)
                gfx.polygon(surface, PLAYER_COLORS[player], pts)
            y += 30

        for player in (0, 1):
            box = pygame.Rect(0, 0, 150, 108)
            box.topright = (cx - 4, 262) if player == 0 else (cx + 154, 262)
            draw_panel(surface, box, accent=PLAYER_COLORS[player], alpha=190, radius=8)
            if player == 1 and self.single and self.info:
                line_y = box.top + 12
                for line in self.info[:5]:
                    for part in wrap_text(line, fonts.tiny, box.width - 20):
                        draw_text(surface, part, fonts.tiny, (200, 192, 216),
                                  topleft=(box.left + 10, line_y))
                        line_y += 16
                continue
            if hidden[player]:
                text = "Zufall!" if player == 0 else "wartet ..."
                draw_text(surface, text, fonts.small, MUTED, center=box.center)
                continue
            special = self.chosen(player).special
            draw_text(surface, "SPEZIAL", fonts.tiny, MUTED, topleft=(box.left + 10, box.top + 7))
            draw_text(surface, special.name, fonts.label, TEXT,
                      topleft=(box.left + 10, box.top + 20))
            line_y = box.top + 44
            for line in wrap_text(special.description, fonts.tiny, box.width - 20)[:3]:
                draw_text(surface, line, fonts.tiny, (200, 192, 216),
                          topleft=(box.left + 10, line_y))
                line_y += 15
            draw_text(surface, f"Abklingzeit {special.cooldown:.1f} s", fonts.tiny, MUTED,
                      bottomleft=(box.left + 10, box.bottom - 6))

    # --- roster strip --------------------------------------------------------------
    def _card_rect(self, index: int) -> pygame.Rect:
        total = CARD_COUNT * CARD_W + (CARD_COUNT - 1) * CARD_GAP
        left = (settings.SCREEN_WIDTH - total) // 2
        return pygame.Rect(left + index * (CARD_W + CARD_GAP), CARD_TOP, CARD_W, CARD_H)

    def _draw_cards(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        current = min(self.picking, self.players - 1)
        hovered = {self.cursors[current]}
        self._draw_random_card(surface, RANDOM_INDEX in hovered and not self.done)
        for i, character in enumerate(ROSTER):
            rect = self._card_rect(i)
            active = i in hovered and not self.done
            lift = -4 if active else 0
            card = rect.move(0, lift)
            gfx.rect(surface, INK, card.inflate(4, 4), border_radius=9)
            gfx.rect(surface, (30, 24, 42) if not active else (46, 36, 62), card,
                     border_radius=8)
            glow_rect = pygame.Rect(card.left + 4, card.top + 4, card.width - 8, card.height - 28)
            gfx.rect(surface, tuple(c // 4 for c in character.accent_color), glow_rect,
                     border_radius=6)
            portrait = render_portrait(character, (CARD_W - 8, CARD_H - 28), _portrait_fighter)
            gfx.blit(surface, portrait, glow_rect.topleft)
            gfx.rect(surface, character.accent_color,
                     (card.left + 8, card.bottom - 25, card.width - 16, 2))
            draw_text(surface, character.name.upper(), fonts.small, TEXT,
                      midbottom=(card.centerx, card.bottom - 2))

        # Cursors: player 1 above, player 2 / CPU below the card.
        cursors = [(0, P1_COLOR, 3, "1P")]
        if self.picking >= 1 and not self.single:
            cursors.append((1, P2_COLOR, 7, "2P" if self.mode == GameMode.PVP else "CPU"))
        for player, color, grow, tag in cursors:
            lift = -4 if self.cursors[player] == self.cursors[current] \
                and not self.done else 0
            rect = self._card_rect(self.cursors[player]).move(0, lift).inflate(grow * 2, grow * 2)
            gfx.rect(surface, color, rect, 3, border_radius=11)
            label = fonts.label.render(tag, True, color)
            if player == 0:
                anchor = label.get_rect(midbottom=(rect.centerx, rect.top - 1))
            else:
                anchor = label.get_rect(midtop=(rect.centerx, rect.bottom))
            gfx.blit(surface, label, anchor)

    def _draw_random_card(self, surface: pygame.Surface, active: bool) -> None:
        """The "?" card: picks a random fighter."""
        fonts = self.app.fonts
        card = self._card_rect(RANDOM_INDEX).move(0, -4 if active else 0)
        gfx.rect(surface, INK, card.inflate(4, 4), border_radius=9)
        gfx.rect(surface, (46, 36, 62) if active else (30, 24, 42), card, border_radius=8)
        inner = pygame.Rect(card.left + 4, card.top + 4, card.width - 8, card.height - 28)
        hue = (self.time * 2) % 3
        tint = [(90, 40, 70), (40, 60, 100), (90, 80, 30)][int(hue)]
        gfx.rect(surface, tint if active else (44, 34, 58), inner, border_radius=6)
        draw_text(surface, "?", fonts.large, GOLD if active else MUTED, outline=2,
                  center=inner.center)
        gfx.rect(surface, GOLD, (card.left + 8, card.bottom - 25, card.width - 16, 2))
        draw_text(surface, "ZUFALL", fonts.small, TEXT, midbottom=(card.centerx, card.bottom - 2))
