"""Round / match logic (best of 3, round timer, K.O. and time-out).

This module contains no pygame code so it can be unit-tested in isolation.
Player indices are ``0`` (player 1) and ``1`` (player 2).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

DRAW = -1  # sentinel winner index for a drawn round / match


class RoundPhase(str, Enum):
    """Phases of a match."""

    INTRO = "intro"            # "Round 1 - Fight!" announcement, no control
    FIGHT = "fight"            # players have control, timer runs
    ROUND_END = "round_end"    # K.O. / time-out announcement
    MATCH_END = "match_end"    # a winner is decided


class RoundEndReason(str, Enum):
    KO = "ko"
    TIME = "time"


class RoundEvent(str, Enum):
    """Events returned by :meth:`RoundManager.update`."""

    ROUND_START = "round_start"   # new round begins -> reset fighters
    FIGHT_START = "fight_start"   # intro over, players gain control
    ROUND_END = "round_end"
    MATCH_END = "match_end"


@dataclass(frozen=True)
class FighterStatus:
    """What the round logic needs to know about a fighter."""

    hp: float
    max_hp: float
    is_ko: bool

    @property
    def hp_ratio(self) -> float:
        return self.hp / self.max_hp if self.max_hp > 0 else 0.0


def decide_round_winner(p1: FighterStatus, p2: FighterStatus) -> int:
    """Return ``0``, ``1`` or :data:`DRAW` for the current state.

    K.O. decides first; otherwise the higher remaining HP *percentage* wins
    (fair for characters with different max HP).
    """
    if p1.is_ko and p2.is_ko:
        return DRAW
    if p2.is_ko:
        return 0
    if p1.is_ko:
        return 1
    if abs(p1.hp_ratio - p2.hp_ratio) < 1e-9:
        return DRAW
    return 0 if p1.hp_ratio > p2.hp_ratio else 1


class RoundManager:
    """Drives rounds, timer and score of one match.

    Draw rule (classic arcade style): a drawn round gives *both* players a
    point. If both reach the required wins at the same time, the match is a
    draw.
    """

    INTRO_TIME = 1.6
    ROUND_END_TIME = 2.6

    def __init__(self, rounds_to_win: int = 2, round_time: float = 60.0) -> None:
        self.rounds_to_win = rounds_to_win
        self.round_time = round_time
        self.reset()

    def reset(self) -> None:
        """Start a brand-new match."""
        self.round_number = 1
        self.wins = [0, 0]
        self.time_left = self.round_time
        self.phase = RoundPhase.INTRO
        self.phase_timer = 0.0
        self.round_winner: int | None = None
        self.end_reason: RoundEndReason | None = None
        self.match_winner: int | None = None

    # ---------------------------------------------------------------- queries
    @property
    def fighting(self) -> bool:
        """True while players are allowed to control their fighters."""
        return self.phase == RoundPhase.FIGHT

    @property
    def is_match_over(self) -> bool:
        return self.phase == RoundPhase.MATCH_END

    # ----------------------------------------------------------------- update
    def update(self, dt: float, p1: FighterStatus,
               p2: FighterStatus) -> list[RoundEvent]:
        """Advance timers by ``dt`` seconds and return what happened."""
        events: list[RoundEvent] = []
        self.phase_timer += dt

        if self.phase == RoundPhase.INTRO:
            if self.phase_timer >= self.INTRO_TIME:
                self._set_phase(RoundPhase.FIGHT)
                events.append(RoundEvent.FIGHT_START)

        elif self.phase == RoundPhase.FIGHT:
            self.time_left = max(0.0, self.time_left - dt)
            if p1.is_ko or p2.is_ko:
                self._end_round(decide_round_winner(p1, p2), RoundEndReason.KO)
                events.append(RoundEvent.ROUND_END)
            elif self.time_left <= 0.0:
                self._end_round(decide_round_winner(p1, p2), RoundEndReason.TIME)
                events.append(RoundEvent.ROUND_END)

        elif self.phase == RoundPhase.ROUND_END:
            if self.phase_timer >= self.ROUND_END_TIME:
                if self._check_match_over():
                    self._set_phase(RoundPhase.MATCH_END)
                    events.append(RoundEvent.MATCH_END)
                else:
                    self.round_number += 1
                    self.time_left = self.round_time
                    self.round_winner = None
                    self.end_reason = None
                    self._set_phase(RoundPhase.INTRO)
                    events.append(RoundEvent.ROUND_START)
        return events

    def _set_phase(self, phase: RoundPhase) -> None:
        self.phase = phase
        self.phase_timer = 0.0

    def _end_round(self, winner: int, reason: RoundEndReason) -> None:
        self.round_winner = winner
        self.end_reason = reason
        if winner == DRAW:
            self.wins[0] += 1
            self.wins[1] += 1
        else:
            self.wins[winner] += 1
        self._set_phase(RoundPhase.ROUND_END)

    def _check_match_over(self) -> bool:
        p1_done = self.wins[0] >= self.rounds_to_win
        p2_done = self.wins[1] >= self.rounds_to_win
        if p1_done and p2_done:
            self.match_winner = DRAW
        elif p1_done:
            self.match_winner = 0
        elif p2_done:
            self.match_winner = 1
        return self.match_winner is not None
