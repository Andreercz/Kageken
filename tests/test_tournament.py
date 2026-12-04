"""Tests for the tournament bracket logic and its screens."""

from __future__ import annotations

import random

import pygame
import pytest

from src.game import settings
from src.game.characters import KAGE, ROSTER, TETSU, YUKI
from src.game.game import Game
from src.game.settings import Difficulty, GameOptions
from src.modes.tournament import (
    ROUND_DIFFICULTY,
    ROUND_NAMES,
    SIZE,
    Match,
    Tournament,
    win_chance,
)


def test_bracket_has_16_participants_with_one_player() -> None:
    t = Tournament.create(KAGE, random.Random(1))
    assert len(t.participants) == SIZE
    assert sum(p.is_player for p in t.participants) == 1
    assert t.participants[t.player_index].stats is KAGE
    assert all(p.stats in ROSTER for p in t.participants)
    assert len(t.rounds) == 1 and len(t.rounds[0]) == 8
    seen = sorted(i for m in t.rounds[0] for i in (m.a, m.b))
    assert seen == list(range(SIZE))          # everybody plays exactly once


def test_player_wins_four_rounds_and_becomes_champion() -> None:
    t = Tournament.create(YUKI, random.Random(2))
    for round_index, name in enumerate(ROUND_NAMES):
        assert t.round_name == name
        assert t.difficulty == ROUND_DIFFICULTY[round_index]
        assert t.opponent() is not None
        assert not t.finished
        t.record_player_result(won=True)
        if round_index < 3:
            assert len(t.rounds[-1]) == 8 >> (round_index + 1)
    assert t.finished and t.player_won
    assert t.reached() == "Turniersieger"


def test_losing_ends_the_tournament_in_that_round() -> None:
    t = Tournament.create(TETSU, random.Random(3))
    t.record_player_result(won=True)
    t.record_player_result(won=False)         # out in the quarter-final
    assert t.finished and not t.player_won
    assert t.player_eliminated
    assert t.reached() == "Viertelfinale"
    assert t.is_out(t.player_index)
    with pytest.raises(RuntimeError):
        t.record_player_result(won=True)


def test_ai_matches_are_simulated_and_winners_advance() -> None:
    t = Tournament.create(KAGE, random.Random(4))
    t.record_player_result(won=True)
    assert all(m.decided for m in t.rounds[0])
    winners = {m.winner for m in t.rounds[0]}
    next_round = {i for m in t.rounds[1] for i in (m.a, m.b)}
    assert winners == next_round
    assert all(t.is_out(m.loser()) for m in t.rounds[0])


def test_simulation_is_weighted_by_stats() -> None:
    strong, weak = ROSTER[3], ROSTER[5]          # Tetsu (125 HP) vs Mamushi (90 HP)
    assert win_chance(strong, weak) > 0.5
    assert win_chance(strong, weak) + win_chance(weak, strong) == pytest.approx(1.0)
    t = Tournament.create(KAGE, random.Random(5))
    wins = 0
    for _ in range(2000):
        match = Match(0, 1)
        t.participants[0] = t.participants[0].__class__("A", strong)
        t.participants[1] = t.participants[1].__class__("B", weak)
        t.simulate(match)
        wins += match.winner == 0
    assert 0.5 < wins / 2000 < 0.75


def test_difficulty_rises_each_round() -> None:
    order = list(Difficulty)
    ranks = [order.index(d) for d in ROUND_DIFFICULTY]
    assert ranks == sorted(ranks) and ranks[0] < ranks[-1]


# --- screens ----------------------------------------------------------------------------
@pytest.fixture()
def app(tmp_path, monkeypatch) -> Game:
    monkeypatch.setattr(settings, "OPTIONS_FILE", tmp_path / "options.json")
    game = Game()
    game.options = GameOptions(record_fights=False)
    return game


def key(scene, code: int) -> None:  # noqa: ANN001
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode=""))


def test_tournament_flow_from_menu_to_champion(app: Game) -> None:
    from src.game.fight_scene import FightScene
    from src.game.rounds import RoundManager
    from src.modes.tournament_scenes import BracketScene, TournamentEndScene, start_tournament

    start_tournament(app, random.Random(6))
    select = app.scene
    key(select, pygame.K_RETURN)
    for _ in range(60):
        select.update(1 / 60)
    bracket = app.scene
    assert isinstance(bracket, BracketScene)
    for _ in range(4):
        bracket.update(1 / 60)
        bracket.draw(app.screen)
        key(bracket, pygame.K_RETURN)
        fight = app.scene
        assert isinstance(fight, FightScene)
        fight.rounds = RoundManager(rounds_to_win=2, round_time=60.0)
        fight.rounds.match_winner = 0          # the player wins this match
        fight.match_over = True
        fight.on_match_end(fight)
        bracket = app.scene
    assert isinstance(app.scene, TournamentEndScene)
    app.scene.update(1 / 60)
    app.scene.draw(app.screen)
    assert app.scene.tournament.player_won


def test_escape_asks_before_leaving_the_bracket(app: Game) -> None:
    from src.game.menu import MainMenuScene
    from src.modes.tournament_scenes import BracketScene

    bracket = BracketScene(app, Tournament.create(KAGE, random.Random(7)))
    app.change_scene(bracket)
    key(bracket, pygame.K_ESCAPE)
    assert bracket.confirm_quit and app.scene is bracket
    bracket.draw(app.screen)
    key(bracket, pygame.K_ESCAPE)
    assert not bracket.confirm_quit
    key(bracket, pygame.K_ESCAPE)
    key(bracket, pygame.K_RETURN)
    assert isinstance(app.scene, MainMenuScene)
