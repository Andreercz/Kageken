"""Saved story progress: unlocked levels and the best stars per level.

Stored as small JSON file (``data/story_progress.json``)::

    {"unlocked": 4, "stars": {"1": 3, "2": 2, "3": 1}}

A missing or broken file simply means "fresh start" - the game never
crashes because of a save file.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from src.game import settings

PROGRESS_FILE: Path = settings.DATA_DIR / "story_progress.json"
LEVEL_COUNT = 30


@dataclass
class StoryProgress:
    """Which levels are open and how many stars each one earned."""

    unlocked: int = 1                                  # highest playable level
    stars: dict[int, int] = field(default_factory=dict)

    # ------------------------------------------------------------- queries
    def is_unlocked(self, level: int) -> bool:
        return 1 <= level <= self.unlocked

    def is_cleared(self, level: int) -> bool:
        return self.stars.get(level, 0) > 0

    def stars_for(self, level: int) -> int:
        return self.stars.get(level, 0)

    @property
    def total_stars(self) -> int:
        return sum(self.stars.values())

    @property
    def cleared_count(self) -> int:
        return sum(1 for value in self.stars.values() if value > 0)

    # ------------------------------------------------------------- changes
    def record_win(self, level: int, stars: int = 1) -> bool:
        """Store a cleared level; unlock the next one.

        Only the best result is kept. Returns True if a new level was unlocked.
        """
        if not self.is_unlocked(level):
            raise ValueError(f"level {level} is still locked")
        stars = max(1, min(3, stars))
        self.stars[level] = max(stars, self.stars.get(level, 0))
        if level == self.unlocked and level < LEVEL_COUNT:
            self.unlocked = level + 1
            return True
        return False

    def reset(self) -> None:
        """Back to the very beginning (only level 1 open, no stars)."""
        self.unlocked = 1
        self.stars.clear()

    # ------------------------------------------------------------ file I/O
    def to_dict(self) -> dict[str, object]:
        return {"unlocked": self.unlocked,
                "stars": {str(k): v for k, v in sorted(self.stars.items())}}

    @classmethod
    def from_dict(cls, data: object) -> StoryProgress:
        """Build from parsed JSON, ignoring anything invalid."""
        if not isinstance(data, dict):
            return cls()
        unlocked = data.get("unlocked", 1)
        if not isinstance(unlocked, int) or isinstance(unlocked, bool):
            unlocked = 1
        unlocked = max(1, min(LEVEL_COUNT, unlocked))
        stars: dict[int, int] = {}
        raw = data.get("stars", {})
        if isinstance(raw, dict):
            for key, value in raw.items():
                try:
                    level = int(key)
                except (TypeError, ValueError):
                    continue
                if (1 <= level <= unlocked and isinstance(value, int)
                        and not isinstance(value, bool) and value > 0):
                    stars[level] = min(3, value)
        return cls(unlocked, stars)

    @classmethod
    def load(cls, path: Path | None = None) -> StoryProgress:
        path = path or PROGRESS_FILE
        try:
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return cls()

    def save(self, path: Path | None = None) -> None:
        """Write the progress; errors are ignored (the game keeps running)."""
        path = path or PROGRESS_FILE
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
            tmp.replace(path)
        except OSError:
            pass
