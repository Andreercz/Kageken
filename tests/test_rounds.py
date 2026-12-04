"""Tests for round / match logic (best of 3, timer, K.O., draws)."""

import pytest

from src.game.rounds import (
    DRAW,
    FighterStatus,
    RoundEndReason,
    RoundEvent,
    RoundManager,
    RoundPhase,
    decide_round_winner,
)

FULL = FighterStatus(hp=100, max_hp=100, is_ko=False)
DEAD = FighterStatus(hp=0, max_hp=100, is_ko=True)


def advance(rm: RoundManager, seconds: float, p1: FighterStatus = FULL,
            p2: FighterStatus = FULL, dt: float = 1 / 60) -> list[RoundEvent]:
    events: list[RoundEvent] = []
    for _ in range(int(round(seconds / dt))):
        events += rm.update(dt, p1, p2)
    return events


def to_fight(rm: RoundManager) -> None:
    advance(rm, RoundManager.INTRO_TIME + 0.05)
    assert rm.phase == RoundPhase.FIGHT


def finish_round(rm: RoundManager, p1: FighterStatus, p2: FighterStatus) -> None:
    """Play from INTRO to the start of the next round (or match end)."""
    to_fight(rm)
    rm.update(1 / 60, p1, p2)
    assert rm.phase == RoundPhase.ROUND_END
    advance(rm, RoundManager.ROUND_END_TIME + 0.05)


# --- winner decision ----------------------------------------------------------
def test_ko_decides_winner() -> None:
    assert decide_round_winner(FULL, DEAD) == 0
    assert decide_round_winner(DEAD, FULL) == 1


def test_double_ko_is_draw() -> None:
    assert decide_round_winner(DEAD, DEAD) == DRAW


def test_timeout_uses_hp_percentage() -> None:
    # Player 2 has more absolute HP but a lower percentage.
    p1 = FighterStatus(hp=60, max_hp=100, is_ko=False)
    p2 = FighterStatus(hp=65, max_hp=130, is_ko=False)
    assert decide_round_winner(p1, p2) == 0


def test_equal_hp_is_draw() -> None:
    assert decide_round_winner(FULL, FULL) == DRAW


# --- phases & timer -----------------------------------------------------------
def test_no_control_during_intro() -> None:
    rm = RoundManager()
    assert rm.phase == RoundPhase.INTRO
    assert not rm.fighting
    to_fight(rm)
    assert rm.fighting


def test_timer_counts_down_only_while_fighting() -> None:
    rm = RoundManager(round_time=60)
    advance(rm, 1.0)  # intro: timer frozen
    assert rm.time_left == pytest.approx(60)
    to_fight(rm)
    before = rm.time_left
    advance(rm, 10.0)
    assert before - rm.time_left == pytest.approx(10, abs=0.05)


def test_time_out_ends_round() -> None:
    rm = RoundManager(round_time=5)
    to_fight(rm)
    hurt = FighterStatus(hp=80, max_hp=100, is_ko=False)
    events = advance(rm, 5.1, p1=FULL, p2=hurt)
    assert RoundEvent.ROUND_END in events
    assert rm.end_reason == RoundEndReason.TIME
    assert rm.round_winner == 0
    assert rm.wins == [1, 0]


def test_ko_ends_round_and_next_round_starts() -> None:
    rm = RoundManager()
    to_fight(rm)
    rm.update(1 / 60, FULL, DEAD)
    assert rm.end_reason == RoundEndReason.KO
    events = advance(rm, RoundManager.ROUND_END_TIME + 0.05)
    assert RoundEvent.ROUND_START in events
    assert rm.round_number == 2
    assert rm.time_left == rm.round_time


# --- best of 3 ------------------------------------------------------------------
def test_two_straight_wins_end_match() -> None:
    rm = RoundManager()
    finish_round(rm, FULL, DEAD)
    assert not rm.is_match_over
    finish_round(rm, FULL, DEAD)
    assert rm.is_match_over
    assert rm.match_winner == 0
    assert rm.wins == [2, 0]


def test_match_can_go_to_third_round() -> None:
    rm = RoundManager()
    finish_round(rm, FULL, DEAD)
    finish_round(rm, DEAD, FULL)
    assert rm.round_number == 3
    assert not rm.is_match_over
    finish_round(rm, DEAD, FULL)
    assert rm.match_winner == 1


def test_draws_can_end_match_as_draw() -> None:
    rm = RoundManager()
    finish_round(rm, DEAD, DEAD)
    finish_round(rm, DEAD, DEAD)
    assert rm.is_match_over
    assert rm.match_winner == DRAW


def test_reset_starts_new_match() -> None:
    rm = RoundManager()
    finish_round(rm, FULL, DEAD)
    finish_round(rm, FULL, DEAD)
    rm.reset()
    assert rm.wins == [0, 0]
    assert rm.round_number == 1
    assert rm.phase == RoundPhase.INTRO
    assert rm.match_winner is None
