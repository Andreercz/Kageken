"""Global constants for Kageken (window, physics, colours, paths)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path

# --- Meta -------------------------------------------------------------------
GAME_TITLE: str = "Kageken"
GAME_VERSION: str = "0.1.0"

# --- Paths ------------------------------------------------------------------
PROJECT_ROOT: Path = Path(__file__).resolve().parents[2]
DATA_DIR: Path = PROJECT_ROOT / "data"
MODELS_DIR: Path = PROJECT_ROOT / "models"
REPORTS_DIR: Path = PROJECT_ROOT / "reports"
OPTIONS_FILE: Path = DATA_DIR / "options.json"

# --- Window -----------------------------------------------------------------
SCREEN_WIDTH: int = 960
SCREEN_HEIGHT: int = 540
FPS: int = 60

# --- Arena / physics (pixels, seconds) ---------------------------------------
GROUND_Y: int = 470          # y coordinate of the floor (fighters stand on it)
STAGE_MARGIN: int = 20       # fighters cannot leave the screen beyond this
GRAVITY: float = 2600.0      # px / s^2

# --- Colours (RGB) ------------------------------------------------------------
BLACK = (0, 0, 0)
WHITE = (240, 240, 240)
SKY_TOP = (18, 14, 32)
SKY_BOTTOM = (58, 30, 62)
MOON = (225, 215, 235)
GROUND_COLOR = (30, 24, 36)
GROUND_LINE = (90, 60, 110)
SHADOW = (8, 6, 12)


# --- Modes & options ---------------------------------------------------------
class GameMode(str, Enum):
    """Who controls player 2."""

    PVP = "pvp"
    PVAI = "pvai"


class Difficulty(str, Enum):
    """AI difficulty (only used in Player vs AI)."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"

    @property
    def label(self) -> str:
        return {"easy": "Leicht", "medium": "Mittel", "hard": "Schwer"}[self.value]


class AIMode(str, Enum):
    """Which AI the CPU opponent uses."""

    AUTO = "auto"      # trained model if available, otherwise rules
    RULES = "rules"    # always the rule-based AI

    @property
    def label(self) -> str:
        return {"auto": "Automatisch", "rules": "Regel-KI"}[self.value]


@dataclass
class GameOptions:
    """User options that persist between sessions."""

    record_fights: bool = True
    ai_mode: AIMode = AIMode.AUTO
    fullscreen: bool = True
    arena: int = 0                      # last chosen map
    # Custom key bindings per player: {action: pygame key code}; empty = default
    key_bindings: list[dict[str, int]] = field(default_factory=lambda: [{}, {}])

    @classmethod
    def load(cls, path: Path | None = None) -> GameOptions:
        """Load options from JSON; fall back to defaults if missing/broken."""
        path = path or OPTIONS_FILE
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            try:
                ai_mode = AIMode(raw.get("ai_mode", AIMode.AUTO.value))
            except ValueError:
                ai_mode = AIMode.AUTO
            keys = raw.get("key_bindings", [{}, {}])
            if not (isinstance(keys, list) and all(isinstance(k, dict) for k in keys)):
                keys = [{}, {}]
            arena = raw.get("arena", 0)
            return cls(record_fights=bool(raw.get("record_fights", True)),
                       ai_mode=ai_mode,
                       fullscreen=bool(raw.get("fullscreen", True)),
                       arena=arena if isinstance(arena, int) and arena >= 0 else 0,
                       key_bindings=(list(keys) + [{}, {}])[:2])
        except (OSError, ValueError, AttributeError):
            return cls()

    def save(self, path: Path | None = None) -> None:
        """Write options as JSON (errors are ignored - options are optional)."""
        path = path or OPTIONS_FILE
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        except OSError:
            pass
