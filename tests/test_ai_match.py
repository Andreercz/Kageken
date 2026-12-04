"""Integration tests: full matches driven by AI controllers (headless)."""

import random

import pytest

from src.controllers.ai_controller import AIController
from src.controllers.base import NO_INPUT, Controller
from src.game.characters import ROSTER
from src.game.fight_scene import FightScene
from src.game.game import Game
from src.game.result_scene import ResultScene
from src.game.settings import Difficulty

MAX_FRAMES = 60 * 60 * 4  # 4 minutes of game time


class IdleController(Controller):
    def get_input(self):  # noqa: D102
        return NO_INPUT


@pytest.fixture(scope="module")
def app() -> Game:
    return Game()


def play(app: Game, fight: FightScene) -> FightScene:
    app.change_scene(fight)
    for _ in range(MAX_FRAMES):
        fight.update(1 / 60)
        if isinstance(app.scene, ResultScene):
            break
    return fight


@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_ai_beats_idle_opponent(app: Game, difficulty: Difficulty) -> None:
    fight = play(app, FightScene(
        app, ROSTER[0], ROSTER[1],
        AIController(difficulty, rng=random.Random(5)), IdleController(),
    ))
    assert fight.rounds.is_match_over
    assert fight.rounds.match_winner == 0


def test_hard_ai_beats_easy_ai_most_of_the_time(app: Game) -> None:
    rng = random.Random(11)
    hard_wins = 0
    for character in ROSTER:
        fight = play(app, FightScene(
            app, character, character,
            AIController(Difficulty.HARD, rng=random.Random(rng.random())),
            AIController(Difficulty.EASY, rng=random.Random(rng.random())),
        ))
        hard_wins += fight.rounds.match_winner == 0
    assert hard_wins >= 5


@pytest.mark.parametrize("character", ROSTER, ids=lambda c: c.name)
def test_every_character_works_with_ai(app: Game, character) -> None:
    fight = play(app, FightScene(
        app, character, ROSTER[(ROSTER.index(character) + 1) % len(ROSTER)],
        AIController(Difficulty.MEDIUM, rng=random.Random(1)),
        AIController(Difficulty.MEDIUM, rng=random.Random(2)),
    ))
    assert fight.rounds.is_match_over
