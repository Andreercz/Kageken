"""Records fights as training data (CRISP-DM: *Data Understanding* source).

Every ``sample_every`` frames a row is written per recorded player:

    game state at the start of the window  ->  action the player chose

The action label is the most meaningful action within the window (an attack
pressed on any frame wins over movement), so short button presses are not
lost even though only every few frames are sampled.

Only *human* players are recorded (the AI should learn from players, not from
itself). Windows in which the player cannot act (hit stun, mid-attack,
K.O.) are skipped because their input has no effect.

Rows are appended to ``data/raw/session_<timestamp>.csv``.
"""

from __future__ import annotations

import csv
import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from src.ai.features import Observation, observe
from src.controllers.actions import Action, input_to_action
from src.controllers.base import FighterInput
from src.game import settings

if TYPE_CHECKING:
    from src.game.fighter import Fighter
    from src.game.projectile import Projectile

RAW_DIR: Path = settings.DATA_DIR / "raw"
DEFAULT_SAMPLE_EVERY = 6           # 60 FPS / 6 = 10 samples per second

META_COLUMNS: list[str] = [
    "timestamp", "match_id", "game_version", "mode", "round", "frame",
    "player_slot", "character", "opponent_character",
]
OBSERVATION_COLUMNS: list[str] = list(Observation.__dataclass_fields__)
LABEL_COLUMN = "action"
CSV_COLUMNS: list[str] = META_COLUMNS + OBSERVATION_COLUMNS + [LABEL_COLUMN]

# Higher value = more important when several actions occur in one window.
ACTION_PRIORITY: dict[Action, int] = {
    Action.SPECIAL: 9, Action.HEAVY: 8, Action.KICK: 7, Action.LIGHT: 6,
    Action.JUMP_FORWARD: 5, Action.JUMP: 4, Action.CROUCH: 3,
    Action.BACK: 2, Action.FORWARD: 2, Action.IDLE: 0,
}


def summarize_window(actions: Iterable[Action]) -> Action:
    """Reduce the actions of one window to a single label.

    Attacks/jumps/crouch win by priority; between plain movements the most
    frequent one wins (ties -> higher priority, e.g. BACK over IDLE).
    """
    actions = list(actions)
    if not actions:
        return Action.IDLE
    top = max(actions, key=lambda a: ACTION_PRIORITY[a])
    if ACTION_PRIORITY[top] > ACTION_PRIORITY[Action.BACK]:
        return top
    counts = Counter(actions)
    return max(counts, key=lambda a: (counts[a], ACTION_PRIORITY[a]))


@dataclass
class _Window:
    """Collects the inputs of one player during one sampling window."""

    observation: Observation
    frame: int
    actions: list[Action] = field(default_factory=list)


class DataLogger:
    """Writes (state, action) samples of human players to CSV."""

    def __init__(
        self,
        mode: str,
        recorded_slots: Iterable[int] = (1, 2),
        out_dir: Path = RAW_DIR,
        sample_every: int = DEFAULT_SAMPLE_EVERY,
        file_prefix: str = "session",
    ) -> None:
        self.mode = mode
        self.recorded_slots = set(recorded_slots)
        self.sample_every = sample_every
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_dir.mkdir(parents=True, exist_ok=True)
        self.path = out_dir / f"{file_prefix}_{stamp}_{uuid.uuid4().hex[:6]}.csv"
        self._buffer: list[dict[str, object]] = []
        self._windows: dict[int, _Window] = {}
        self.rows_written = 0
        self.match_id = ""
        self.start_match()

    # ---------------------------------------------------------------- control
    def start_match(self) -> None:
        """Begin a new match (new match id)."""
        self.flush()
        self.match_id = uuid.uuid4().hex[:12]
        self._windows.clear()

    def end_round(self) -> None:
        """Drop open windows (state of the next round is unrelated)."""
        self._windows.clear()
        self.flush()

    # ------------------------------------------------------------------ frame
    def record_frame(
        self,
        frame: int,
        round_number: int,
        fighters: tuple[Fighter, Fighter],
        inputs: tuple[FighterInput, FighterInput],
        projectiles: Iterable[Projectile] = (),
    ) -> None:
        """Feed one logic frame. Call *before* the fighters are updated."""
        projectiles = list(projectiles)
        for index, slot in enumerate((1, 2)):
            if slot not in self.recorded_slots:
                continue
            me, opp = fighters[index], fighters[1 - index]
            window = self._windows.get(slot)

            if window is not None and frame - window.frame >= self.sample_every:
                self._emit(slot, window, round_number, me, opp)
                window = None
                del self._windows[slot]

            if window is None:
                if not me.can_act:
                    continue  # inputs have no effect right now
                window = _Window(observe(me, opp, projectiles), frame)
                self._windows[slot] = window
            window.actions.append(input_to_action(inputs[index], me.facing))

    def _emit(self, slot: int, window: _Window, round_number: int,
              me: Fighter, opp: Fighter) -> None:
        row: dict[str, object] = {
            "timestamp": datetime.now().isoformat(timespec="milliseconds"),
            "match_id": self.match_id,
            "game_version": settings.GAME_VERSION,
            "mode": self.mode,
            "round": round_number,
            "frame": window.frame,
            "player_slot": slot,
            "character": me.stats.name,
            "opponent_character": opp.stats.name,
        }
        row.update(window.observation.to_dict())
        row[LABEL_COLUMN] = summarize_window(window.actions).value
        self._buffer.append(row)

    # -------------------------------------------------------------------- I/O
    def flush(self) -> None:
        """Append buffered rows to the CSV file."""
        if not self._buffer:
            return
        new_file = not self.path.exists()
        with self.path.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
            if new_file:
                writer.writeheader()
            writer.writerows(self._buffer)
        self.rows_written += len(self._buffer)
        self._buffer.clear()

    def close(self) -> None:
        """Write remaining rows (call when leaving the fight)."""
        self._windows.clear()
        self.flush()
