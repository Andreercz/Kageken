"""User interface style kit and the fight HUD.

Everything here works in logical coordinates (960x540) and draws through
:mod:`src.game.gfx`, so it stays sharp at any resolution.

Style: dark translucent panels, gold accents, condensed headlines
(Avenir Next Condensed with fallbacks) and slanted fighting-game shapes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pygame

from src.game import gfx, settings
from src.game.fighter import Fighter

if TYPE_CHECKING:
    from src.game.characters import CharacterStats

# --- palette ---------------------------------------------------------------------------
TEXT = (240, 234, 248)
MUTED = (160, 150, 182)
GOLD = (244, 200, 72)
INK = (12, 8, 18)
PANEL = (20, 15, 30)
PLAYER_COLORS = ((236, 64, 86), (66, 152, 246))

TITLE_FONTS = "avenirnextcondensed,dincondensed,arialnarrow,impact"
BODY_FONTS = "avenirnext,helveticaneue,segoeui,verdana"

# --- HUD geometry ----------------------------------------------------------------------
BAR_WIDTH = 330
BAR_HEIGHT = 22
BAR_SKEW = 12
BAR_MARGIN_X = 104          # room for the portrait medallion
BAR_Y = 26
MEDALLION_RADIUS = 36
TRAIL_SPEED = 25.0          # HP per second the damage trail catches up


class Fonts:
    """Shared fonts (created after ``pygame.init()`` and after every resize)."""

    def __init__(self) -> None:
        self.tiny = gfx.Font.system(BODY_FONTS, 11, bold=True)
        self.small = gfx.Font.system(BODY_FONTS, 13, bold=True)
        self.normal = gfx.Font.system(BODY_FONTS, 17, bold=True)
        self.label = gfx.Font.system(TITLE_FONTS, 17)
        self.menu = gfx.Font.system(TITLE_FONTS, 24)
        self.medium = gfx.Font.system(TITLE_FONTS, 28)
        self.timer = gfx.Font.system(TITLE_FONTS, 40)
        self.large = gfx.Font.system(TITLE_FONTS, 58)
        self.huge = gfx.Font.system(TITLE_FONTS, 118)


# =============================================================================
# Style kit
# =============================================================================
_panel_cache: dict[tuple[object, ...], pygame.Surface] = {}


def _cached_panel(size: tuple[int, int], fill: tuple[int, int, int, int],
                  radius: int) -> pygame.Surface:
    key = (size, fill, radius, gfx.SCALE)
    panel = _panel_cache.get(key)
    if panel is None:
        if len(_panel_cache) > 64:
            _panel_cache.clear()
        panel = gfx.surface(size, alpha=True)
        gfx.rect(panel, fill, (0, 0, size[0], size[1]), border_radius=radius)
        _panel_cache[key] = panel
    return panel


def draw_panel(surface: pygame.Surface, rect: pygame.Rect,
               accent: tuple[int, int, int] | None = None, alpha: int = 205,
               radius: int = 10) -> None:
    """Dark translucent panel with a thin frame and an optional accent stripe."""
    gfx.blit(surface, _cached_panel(rect.size, (*PANEL, alpha), radius), rect.topleft)
    gfx.rect(surface, (70, 58, 94), rect, 1, border_radius=radius)
    if accent is not None:
        gfx.rect(surface, accent, (rect.left + radius, rect.top - 1, rect.width - 2 * radius, 3))


def draw_text(surface: pygame.Surface, text: str, font: gfx.Font,
              color: tuple[int, int, int], outline: float = 0, **anchor: Any) -> pygame.Rect:
    """Draw text at an anchor (e.g. ``midtop=(480, 20)``), optionally outlined.

    Returns the logical rectangle the text occupies.
    """
    label = font.render(text, True, color)
    rect = label.get_rect(**anchor)
    if outline > 0:
        image = _outlined(font, text, color, outline)
        gfx.blit(surface, image, (rect.x - outline, rect.y - outline))
    else:
        gfx.blit(surface, label, rect)
    return rect


def _outlined(font: gfx.Font, text: str, color: tuple[int, int, int],
              outline: float) -> pygame.Surface:
    """Text with a dark outline, composed once and cached."""
    key = ("outline", text, tuple(color), outline)
    image = font.derived.get(key)
    if image is None:
        label = font.render(text, True, color)
        dark = font.render(text, True, INK)
        pad = gfx.px(outline)
        image = pygame.Surface((label.image.get_width() + 2 * pad,
                                label.image.get_height() + 2 * pad), pygame.SRCALPHA)
        steps = 12
        for i in range(steps):
            angle = 2 * math.pi * i / steps
            image.blit(dark.image, (pad + round(math.cos(angle) * pad),
                                    pad + round(math.sin(angle) * pad)))
        image.blit(label.image, (pad, pad))
        if len(font.derived) > 200:
            font.derived.clear()
        font.derived[key] = image
    return image


def draw_center_text(surface: pygame.Surface, text: str, font: gfx.Font,
                     color: tuple[int, int, int], y: int) -> None:
    """Big centred text with an outline (used for announcements)."""
    draw_text(surface, text, font, color, outline=max(2.0, font.size(text)[1] / 24),
              midtop=(settings.SCREEN_WIDTH // 2, y))


def draw_banner(surface: pygame.Surface, center_y: float, height: float,
                color: tuple[int, int, int] = GOLD) -> None:
    """Full-width dark band with glowing edges behind announcements."""
    top = center_y - height / 2
    gfx.blit(surface, _cached_panel((settings.SCREEN_WIDTH, int(height)), (*INK, 170), 0),
             (0, top))
    for y in (top, top + height):
        gfx.line(surface, color, (0, y), (settings.SCREEN_WIDTH, y), 2)


def wrap_text(text: str, font: gfx.Font, width: int) -> list[str]:
    """Split text into lines that fit into ``width`` logical pixels."""
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if font.size(candidate)[0] <= width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_key_hints(surface: pygame.Surface, font: gfx.Font,
                   hints: list[tuple[str, str]], y: float) -> None:
    """Row of key caps with labels, centred: ``[("Enter", "Bestätigen"), ...]``."""
    parts = []
    total = 0.0
    for key, label in hints:
        key_text = font.render(key, True, TEXT)
        label_text = font.render(label, True, MUTED)
        width = key_text.get_width() + 12 + 6 + label_text.get_width()
        parts.append((key_text, label_text, width))
        total += width + 22
    x = (settings.SCREEN_WIDTH - (total - 22)) / 2
    for key_text, label_text, width in parts:
        cap = pygame.Rect(int(x), int(y), key_text.get_width() + 12, key_text.get_height() + 4)
        gfx.rect(surface, (44, 36, 60), cap, border_radius=4)
        gfx.rect(surface, (100, 88, 128), cap, 1, border_radius=4)
        gfx.blit(surface, key_text, (cap.x + 6, cap.y + 2))
        gfx.blit(surface, label_text, (cap.right + 6, cap.y + 2))
        x += width + 22


def slanted(x0: float, y0: float, width: float, height: float, skew: float,
            mirror: bool = False) -> list[tuple[float, float]]:
    """Parallelogram leaning right (or left when mirrored around the screen centre)."""
    pts = [(x0 + skew, y0), (x0 + width, y0), (x0 + width - skew, y0 + height), (x0, y0 + height)]
    if mirror:
        pts = [(settings.SCREEN_WIDTH - x, y) for x, y in pts]
    return pts


_portrait_masks: dict[tuple[str, int, float], pygame.Surface] = {}


def round_portrait(stats: CharacterStats, diameter: int) -> pygame.Surface:
    """Circular head portrait (pixel surface, cached)."""
    key = (stats.name, diameter, gfx.SCALE)
    image = _portrait_masks.get(key)
    if image is None:
        from src.game.graphics.fighter_renderer import render_portrait

        portrait = render_portrait(stats, (diameter, diameter),
                                   lambda s: Fighter(s, x=0, facing=1),
                                   crop_height=0.42, center_dy=0.2)
        mask = gfx.surface((diameter, diameter), alpha=True)
        gfx.circle(mask, (255, 255, 255, 255), (diameter / 2, diameter / 2), diameter / 2)
        image = portrait.copy()
        image.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        _portrait_masks[key] = image
    return image


def star_points(center: tuple[float, float], radius: float,
                inner: float = 0.45) -> list[tuple[float, float]]:
    """Corner points of a five-pointed star (tip pointing up)."""
    cx, cy = center
    points = []
    for i in range(10):
        r = radius if i % 2 == 0 else radius * inner
        angle = -math.pi / 2 + i * math.pi / 5
        points.append((cx + math.cos(angle) * r, cy + math.sin(angle) * r))
    return points


STAR_ON = (255, 206, 64)
STAR_OFF = (70, 62, 86)


def draw_star(surface: pygame.Surface, center: tuple[float, float], radius: float,
              filled: bool = True) -> None:
    """A gold star (or an empty grey slot) with a dark outline."""
    gfx.polygon(surface, INK, star_points(center, radius + 2.5, 0.47))
    gfx.polygon(surface, STAR_ON if filled else STAR_OFF, star_points(center, radius))
    if filled:
        cx, cy = center
        gfx.polygon(surface, (255, 240, 170),
                    star_points((cx - radius * 0.12, cy - radius * 0.12), radius * 0.42))


def draw_medallion(surface: pygame.Surface, stats: CharacterStats, center: tuple[float, float],
                   radius: float, ring: tuple[int, int, int], glow: float = 0.0) -> None:
    """Portrait in a round frame with a coloured ring."""
    gfx.circle(surface, INK, center, radius + 4)
    gfx.circle(surface, ring, center, radius + 2.5)
    gfx.circle(surface, (34, 26, 48), center, radius)
    inner = (min(255, stats.accent_color[0] // 3 + 30), stats.accent_color[1] // 3 + 20,
             stats.accent_color[2] // 3 + 40)
    gfx.circle(surface, inner, (center[0], center[1] + radius * 0.25), radius * 0.8)
    image = round_portrait(stats, int(radius * 2))
    gfx.blit(surface, image, (center[0] - radius, center[1] - radius))
    if glow > 0:
        gfx.circle(surface, ring, center, radius + 6 + glow * 3, 2)


# =============================================================================
# Fight HUD
# =============================================================================
_top_shade: dict[float, pygame.Surface] = {}


def draw_hud_backdrop(surface: pygame.Surface) -> None:
    """Soft dark gradient at the top so the HUD reads well on any background."""
    image = _top_shade.get(gfx.SCALE)
    if image is None:
        height = 120
        image = gfx.surface((settings.SCREEN_WIDTH, height), alpha=True)
        for y in range(height):
            alpha = int(150 * (1 - y / height) ** 1.6)
            gfx.rect(image, (6, 4, 12, alpha), (0, y, settings.SCREEN_WIDTH, 1))
        _top_shade.clear()
        _top_shade[gfx.SCALE] = image
    gfx.blit(surface, image, (0, 0))


def hp_color(ratio: float) -> tuple[int, int, int]:
    """Gold when healthy, orange in the middle, red when critical."""
    if ratio > 0.5:
        return GOLD
    if ratio > 0.25:
        t = (ratio - 0.25) / 0.25
        return (244, int(120 + 80 * t), int(50 + 22 * t))
    return (236, 64, 56)


class HealthBar:
    """Health bar with portrait, damage trail, name and special meter for one fighter."""

    def __init__(self, fighter: Fighter, side: str) -> None:
        if side not in ("left", "right"):
            raise ValueError("side must be 'left' or 'right'")
        self.fighter = fighter
        self.side = side
        self.trail = float(fighter.hp)
        self.time = 0.0

    @property
    def mirror(self) -> bool:
        return self.side == "right"

    def reset(self) -> None:
        self.trail = float(self.fighter.hp)

    def update(self, dt: float) -> None:
        """Let the trail slowly follow the real HP."""
        self.time += dt
        if self.trail > self.fighter.hp:
            self.trail = max(self.fighter.hp, self.trail - TRAIL_SPEED * dt)
        else:
            self.trail = float(self.fighter.hp)

    def _x(self, x: float) -> float:
        return settings.SCREEN_WIDTH - x if self.mirror else x

    def draw(self, surface: pygame.Surface, font: gfx.Font, small_font: gfx.Font) -> None:
        f = self.fighter
        player = 1 if self.mirror else 0
        color = PLAYER_COLORS[player]
        ready = f.special_ready

        # Portrait medallion in the corner
        pulse = (math.sin(self.time * 6) + 1) / 2 if ready else 0.0
        draw_medallion(surface, f.stats, (self._x(54), 54), MEDALLION_RADIUS, color, pulse)

        # Health bar (slanted, fills from the portrait side)
        x0, y0 = BAR_MARGIN_X, BAR_Y
        gfx.polygon(surface, INK, slanted(x0 - 3, y0 - 3, BAR_WIDTH + 6, BAR_HEIGHT + 6,
                                          BAR_SKEW, self.mirror))
        gfx.polygon(surface, (46, 34, 56), slanted(x0, y0, BAR_WIDTH, BAR_HEIGHT, BAR_SKEW,
                                                   self.mirror))
        hp_ratio = max(0.0, f.hp / f.max_hp)
        trail_ratio = max(0.0, self.trail / f.max_hp)
        self._fill(surface, trail_ratio, (255, 244, 236))
        self._fill(surface, hp_ratio, hp_color(hp_ratio), shine=True)
        gfx.polygon(surface, (230, 222, 240), slanted(x0, y0, BAR_WIDTH, BAR_HEIGHT, BAR_SKEW,
                                                      self.mirror), 1.5)

        # Name and title under the bar
        name_x = self._x(x0 + 4)
        anchor = "topright" if self.mirror else "topleft"
        name_anchor: dict[str, Any] = {anchor: (name_x, y0 + BAR_HEIGHT + 2)}
        name_rect = draw_text(surface, f.stats.name.upper(), font, TEXT, outline=1.5,
                              **name_anchor)
        title_x = name_rect.left - 8 if self.mirror else name_rect.right + 8
        title_anchor: dict[str, Any] = {
            "bottomright" if self.mirror else "bottomleft": (title_x, name_rect.bottom - 6)}
        draw_text(surface, f.stats.title, small_font, MUTED, **title_anchor)

        # Special meter
        self._draw_special_meter(surface, small_font, y0 + BAR_HEIGHT + 38)

    def _fill(self, surface: pygame.Surface, ratio: float, color: tuple[int, int, int],
              shine: bool = False) -> None:
        if ratio <= 0:
            return
        x0, y0 = BAR_MARGIN_X, BAR_Y
        length = (BAR_WIDTH - BAR_SKEW) * ratio + BAR_SKEW
        gfx.polygon(surface, color, slanted(x0, y0, length, BAR_HEIGHT, BAR_SKEW, self.mirror))
        if shine:
            top = BAR_HEIGHT * 0.42
            light = tuple(min(255, c + 45) for c in color)
            gfx.polygon(surface, light, slanted(x0 + BAR_SKEW * (1 - top / BAR_HEIGHT), y0,
                                                length - BAR_SKEW * (1 - top / BAR_HEIGHT), top,
                                                BAR_SKEW * top / BAR_HEIGHT, self.mirror))

    def _draw_special_meter(self, surface: pygame.Surface, font: gfx.Font, y: float) -> None:
        f = self.fighter
        cd = f.stats.special.cooldown
        ratio = 1.0 if cd <= 0 else 1.0 - f.special_cooldown / cd
        x0, width, height, skew = BAR_MARGIN_X + 4, 150, 7, 5
        gfx.polygon(surface, INK, slanted(x0 - 2, y - 2, width + 4, height + 4, skew,
                                          self.mirror))
        if ratio > 0:
            color = f.stats.accent_color if f.special_ready else (120, 110, 140)
            gfx.polygon(surface, color, slanted(x0, y, (width - skew) * ratio + skew, height,
                                                skew, self.mirror))
        label = "SPEZIAL BEREIT" if f.special_ready else "SPEZIAL"
        color = f.stats.accent_color if f.special_ready else MUTED
        label_anchor: dict[str, Any] = {
            "midright" if self.mirror else "midleft": (self._x(x0 + width + 8), y + height / 2)}
        draw_text(surface, label, font, color, **label_anchor)


@dataclass
class HitSpark:
    """Short-lived visual effect at a hit position."""

    x: int
    y: int
    blocked: bool
    life: int = 10

    def update(self) -> None:
        self.life -= 1

    @property
    def alive(self) -> bool:
        return self.life > 0

    def draw(self, surface: pygame.Surface) -> None:
        from src.game.graphics.effects import draw_hit_spark

        draw_hit_spark(surface, (self.x, self.y), self.life, 10, self.blocked,
                       seed=self.x * 31 + self.y)


COMBO_SHOW = 1.4            # seconds the combo counter stays after the last hit
COMBO_COLOR = (255, 176, 64)


class ComboDisplay:
    """Fighting-game combo counter ("3 TREFFER") for one side of the screen.

    It watches the combo the *opponent* is taking (``Fighter.combo_hits``)
    and keeps the last count visible for a moment after the combo ends.
    """

    def __init__(self, side: str) -> None:
        self.side = side
        self.reset()

    def reset(self) -> None:
        self.hits = 0
        self.finisher = ""
        self.timer = 0.0
        self.pop = 0.0

    def update(self, dt: float, hits: int, finisher: str = "") -> None:
        """Feed the opponent's current combo length (0 when no combo runs)."""
        if hits >= 2 and hits != self.hits:
            self.hits, self.timer, self.pop = hits, COMBO_SHOW, 1.0
            self.finisher = finisher
        else:
            self.timer = max(0.0, self.timer - dt)
            self.pop = max(0.0, self.pop - dt * 6)
            if self.timer <= 0:
                self.hits = 0
        if hits >= 2:
            self.finisher = finisher

    @property
    def visible(self) -> bool:
        return self.timer > 0 and self.hits >= 2

    def draw(self, surface: pygame.Surface, fonts: Fonts) -> None:
        if not self.visible:
            return
        right = self.side == "right"
        slide = (1 - min(1.0, (COMBO_SHOW - self.timer) * 8)) * 40
        x = settings.SCREEN_WIDTH - 28 + slide if right else 28 - slide
        y = 150 - self.pop * 8
        anchor = "topright" if right else "topleft"
        rect = draw_text(surface, f"{self.hits}", fonts.large, COMBO_COLOR, outline=3,
                         **{anchor: (x, y)})
        label_x = rect.left - 8 if right else rect.right + 8
        label_anchor = "bottomright" if right else "bottomleft"
        draw_text(surface, "TREFFER", fonts.medium, TEXT, outline=2,
                  **{label_anchor: (label_x, rect.bottom - 14)})
        if self.finisher:
            draw_text(surface, self.finisher.upper() + "!", fonts.small, GOLD, outline=1.5,
                      **{anchor: (x, rect.bottom - 6)})


BUTTON_NAMES = {"light": "Leicht", "heavy": "Stark", "kick": "Tritt", "special": "Spezial"}


def draw_combo_list(surface: pygame.Surface, fonts: Fonts, rect: pygame.Rect) -> None:
    """Panel with all combos (shown next to the pause menu)."""
    from src.game.attacks import COMBO_LIST

    draw_panel(surface, rect, accent=COMBO_COLOR)
    draw_text(surface, "COMBOS", fonts.medium, COMBO_COLOR, outline=1.5,
              midtop=(rect.centerx, rect.top + 8))
    y = rect.top + 50
    for combo in COMBO_LIST:
        buttons = " · ".join(BUTTON_NAMES[b.value] for b in combo.buttons)
        draw_text(surface, combo.name, fonts.small, GOLD, topleft=(rect.left + 14, y))
        draw_text(surface, buttons, fonts.small, TEXT, topright=(rect.right - 14, y))
        draw_text(surface, combo.description, fonts.tiny, MUTED, topleft=(rect.left + 14, y + 17))
        y += 40
    draw_text(surface, "Taste drücken, während der vorige Angriff trifft.", fonts.tiny,
              MUTED, midbottom=(rect.centerx, rect.bottom - 8))


def draw_timer(surface: pygame.Surface, font: gfx.Font, time_left: float) -> None:
    """Round timer in a shield-shaped frame between the health bars."""
    seconds = max(0, math.ceil(time_left))
    color = (246, 86, 80) if seconds <= 10 else TEXT
    cx, top, w, h = settings.SCREEN_WIDTH / 2, BAR_Y - 14, 76, 62
    shield = [(cx - w / 2, top), (cx + w / 2, top), (cx + w / 2, top + h * 0.7),
              (cx, top + h), (cx - w / 2, top + h * 0.7)]
    outer = [(cx - w / 2 - 3, top - 3), (cx + w / 2 + 3, top - 3),
             (cx + w / 2 + 3, top + h * 0.7 + 1), (cx, top + h + 4),
             (cx - w / 2 - 3, top + h * 0.7 + 1)]
    gfx.polygon(surface, INK, outer)
    gfx.polygon(surface, PANEL, shield)
    gfx.polygon(surface, GOLD, shield, 2)
    draw_text(surface, f"{seconds:02d}", font, color, center=(cx, top + h * 0.42))


def draw_round_wins(surface: pygame.Surface, wins: list[int], rounds_to_win: int) -> None:
    """One diamond per round to win, next to the timer (filled = won)."""
    y = BAR_Y + BAR_HEIGHT + 18
    size = 6.5
    for player in (0, 1):
        for i in range(rounds_to_win):
            offset = 64 + i * 18
            x = settings.SCREEN_WIDTH / 2 + (offset if player else -offset)
            diamond = [(x, y - size), (x + size, y), (x, y + size), (x - size, y)]
            gfx.polygon(surface, INK, [(px + (px - x) * 0.35, py + (py - y) * 0.35)
                                       for px, py in diamond])
            if i < wins[player]:
                gfx.polygon(surface, GOLD, diamond)
            gfx.polygon(surface, (220, 210, 235), diamond, 1)
