"""Keyboard controller with configurable key bindings for both players."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, fields, replace

import pygame

from src.controllers.base import Controller, FighterInput


@dataclass(frozen=True)
class KeyBindings:
    """Mapping of fighter actions to pygame key codes."""

    left: int
    right: int
    jump: int
    crouch: int
    light: int
    heavy: int
    kick: int
    special: int

    def to_dict(self) -> dict[str, int]:
        """Plain dict for saving in the options file."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, object], default: KeyBindings) -> KeyBindings:
        """Bindings from saved data; missing or broken entries keep the default."""
        values = {f.name: getattr(default, f.name) for f in fields(cls)}
        for name in values:
            value = data.get(name)
            if isinstance(value, int) and not isinstance(value, bool) and value > 0:
                values[name] = value
        return cls(**values)

    def with_key(self, action: str, key: int) -> KeyBindings:
        return replace(self, **{action: key})

    def action_for(self, key: int) -> str | None:
        """Which action uses ``key`` (None if unused)."""
        for f in fields(self):
            if getattr(self, f.name) == key:
                return f.name
        return None


# Actions in display order with their German labels.
ACTIONS: list[tuple[str, str]] = [
    ("left", "Links"),
    ("right", "Rechts"),
    ("jump", "Springen"),
    ("crouch", "Ducken"),
    ("light", "Leichter Schlag"),
    ("heavy", "Starker Schlag"),
    ("kick", "Tritt"),
    ("special", "Spezialattacke"),
]

# Keys that keep their fixed meaning and cannot be assigned.
RESERVED_KEYS = frozenset({pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER,
                           pygame.K_F1, pygame.K_F11, pygame.K_BACKSPACE})

KEY_NAMES = {
    pygame.K_LEFT: "Links", pygame.K_RIGHT: "Rechts", pygame.K_UP: "Hoch",
    pygame.K_DOWN: "Runter", pygame.K_SPACE: "Leertaste", pygame.K_LSHIFT: "Shift L",
    pygame.K_RSHIFT: "Shift R", pygame.K_LCTRL: "Strg L", pygame.K_RCTRL: "Strg R",
    pygame.K_LALT: "Alt L", pygame.K_RALT: "Alt R", pygame.K_TAB: "Tab",
    pygame.K_LMETA: "Cmd L", pygame.K_RMETA: "Cmd R",
}


def key_label(key: int) -> str:
    """Readable German name of a key (for the controls table)."""
    if key in KEY_NAMES:
        return KEY_NAMES[key]
    name = pygame.key.name(key)
    if not name:
        return f"#{key}"
    if name.startswith("[") and name.endswith("]"):      # numpad keys
        return "Num " + name[1:-1]
    return name.upper() if len(name) == 1 else name.capitalize()


PLAYER1_KEYS = KeyBindings(
    left=pygame.K_a, right=pygame.K_d, jump=pygame.K_w, crouch=pygame.K_s,
    light=pygame.K_f, heavy=pygame.K_g, kick=pygame.K_h, special=pygame.K_r,
)

PLAYER2_KEYS = KeyBindings(
    left=pygame.K_LEFT, right=pygame.K_RIGHT, jump=pygame.K_UP,
    crouch=pygame.K_DOWN, light=pygame.K_j, heavy=pygame.K_k,
    kick=pygame.K_l, special=pygame.K_u,
)

DEFAULT_BINDINGS = (PLAYER1_KEYS, PLAYER2_KEYS)

KeyState = Sequence[bool]


def bindings_from_options(saved: Sequence[Mapping[str, object]]) -> list[KeyBindings]:
    """Both players' bindings from the saved options (defaults where missing)."""
    result = []
    for player, default in enumerate(DEFAULT_BINDINGS):
        data = saved[player] if player < len(saved) else {}
        result.append(KeyBindings.from_dict(data, default))
    return result


class KeyboardController(Controller):
    """Reads the keyboard and converts it into :class:`FighterInput`.

    Attack buttons are edge triggered: holding a key fires only once.
    """

    def __init__(
        self,
        bindings: KeyBindings,
        key_source: Callable[[], KeyState] = pygame.key.get_pressed,
    ) -> None:
        self.bindings = bindings
        self._key_source = key_source
        self._previous: dict[str, bool] = {}

    def reset(self) -> None:
        self._previous.clear()

    def _pressed_once(self, name: str, keys: KeyState) -> bool:
        """Return True only on the frame the key goes from up to down."""
        down = bool(keys[getattr(self.bindings, name)])
        was_down = self._previous.get(name, False)
        self._previous[name] = down
        return down and not was_down

    def get_input(self) -> FighterInput:
        keys = self._key_source()
        b = self.bindings
        return FighterInput(
            left=bool(keys[b.left]),
            right=bool(keys[b.right]),
            jump=bool(keys[b.jump]),
            crouch=bool(keys[b.crouch]),
            light=self._pressed_once("light", keys),
            heavy=self._pressed_once("heavy", keys),
            kick=self._pressed_once("kick", keys),
            special=self._pressed_once("special", keys),
        )
