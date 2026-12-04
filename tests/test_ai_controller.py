"""Tests for actions, observations and the rule-based AI controller."""

import random

import pytest

from src.ai.features import MODEL_FEATURES, model_feature_vector, observe
from src.controllers.actions import ALL_ACTIONS, Action, action_to_input, input_to_action
from src.controllers.ai_controller import (
    DIFFICULTY_PROFILES,
    AIController,
    Policy,
    RuleBasedPolicy,
)
from src.controllers.base import NO_INPUT, FighterInput
from src.game.characters import KAGE, YUKI
from src.game.fighter import Fighter
from src.game.projectile import Projectile
from src.game.settings import Difficulty

DT = 1 / 60


class ConstantPolicy(Policy):
    """Always returns the same action (to isolate controller behaviour)."""

    def __init__(self, action: Action) -> None:
        self.action = action

    def choose(self, obs, me, rng):  # noqa: D102
        return self.action


def pair(distance: float = 300) -> tuple[Fighter, Fighter]:
    me = Fighter(KAGE, x=300, facing=1)
    opp = Fighter(KAGE, x=300 + distance, facing=-1)
    return me, opp


# --- actions ------------------------------------------------------------------
@pytest.mark.parametrize("facing", [1, -1])
def test_forward_points_towards_opponent(facing: int) -> None:
    inp = action_to_input(Action.FORWARD, facing)
    assert inp.right == (facing == 1)
    assert inp.left == (facing == -1)


@pytest.mark.parametrize("facing", [1, -1])
@pytest.mark.parametrize("action", ALL_ACTIONS)
def test_action_input_roundtrip(action: Action, facing: int) -> None:
    assert input_to_action(action_to_input(action, facing), facing) == action


def test_attacks_are_only_pressed_on_first_frame() -> None:
    assert action_to_input(Action.HEAVY, 1, first_frame=True).heavy
    assert not action_to_input(Action.HEAVY, 1, first_frame=False).heavy


# --- observation ----------------------------------------------------------------
def test_observation_values() -> None:
    me, opp = pair(250)
    opp.hp = 50
    obs = observe(me, opp)
    assert obs.distance == pytest.approx(250)
    assert obs.opp_hp_ratio == pytest.approx(0.5)
    assert not obs.projectile_incoming
    assert len(model_feature_vector(obs)) == len(MODEL_FEATURES)


def test_observation_detects_incoming_projectile_only() -> None:
    me, opp = pair(400)
    towards = Projectile(opp, YUKI.special, opp.x - 50, 400, direction=-1)
    away = Projectile(opp, YUKI.special, opp.x + 50, 400, direction=1)
    assert observe(me, opp, [towards]).projectile_incoming
    assert not observe(me, opp, [away]).projectile_incoming


# --- controller -------------------------------------------------------------------
def test_unbound_ai_does_nothing() -> None:
    assert AIController().get_input() == NO_INPUT


def test_ai_only_produces_inputs_and_never_changes_fighters() -> None:
    me, opp = pair(100)
    ai = AIController(Difficulty.HARD, rng=random.Random(0))
    ai.bind(me, opp)
    before = (me.x, me.hp, opp.x, opp.hp)
    for _ in range(200):
        assert isinstance(ai.get_input(), FighterInput)
    assert (me.x, me.hp, opp.x, opp.hp) == before


def test_reaction_delay() -> None:
    me, opp = pair(300)
    ai = AIController(Difficulty.EASY, policy=ConstantPolicy(Action.IDLE),
                      rng=random.Random(0))
    ai.bind(me, opp)
    delay = DIFFICULTY_PROFILES[Difficulty.EASY].reaction_frames
    for _ in range(delay + 1):
        ai.get_input()
    opp.x = 700  # opponent suddenly moves
    ai.get_input()
    assert ai.perceived_observation().distance == pytest.approx(300)
    for _ in range(delay):
        ai.get_input()
    assert ai.perceived_observation().distance == pytest.approx(400)


def _mistake_share(difficulty: Difficulty, decisions: int = 600) -> float:
    me, opp = pair(300)
    ai = AIController(difficulty, policy=ConstantPolicy(Action.IDLE),
                      rng=random.Random(42))
    ai.bind(me, opp)
    mistakes = 0
    for _ in range(decisions):
        ai._frames_until_decision = 0  # force a decision every frame
        ai.get_input()
        mistakes += ai.last_was_mistake
    return mistakes / decisions


@pytest.mark.parametrize("difficulty", list(Difficulty))
def test_mistake_rate_matches_profile(difficulty: Difficulty) -> None:
    expected = DIFFICULTY_PROFILES[difficulty].mistake_rate
    assert _mistake_share(difficulty) == pytest.approx(expected, abs=0.06)


def test_harder_ai_reacts_faster_and_errs_less() -> None:
    easy = DIFFICULTY_PROFILES[Difficulty.EASY]
    medium = DIFFICULTY_PROFILES[Difficulty.MEDIUM]
    hard = DIFFICULTY_PROFILES[Difficulty.HARD]
    assert easy.reaction_frames > medium.reaction_frames > hard.reaction_frames
    assert easy.mistake_rate > medium.mistake_rate > hard.mistake_rate


# --- rule-based policy ------------------------------------------------------------
def _choices(me: Fighter, opp: Fighter, n: int = 300, projectiles=()) -> dict:
    policy = RuleBasedPolicy()
    rng = random.Random(1)
    obs = observe(me, opp, projectiles)
    counts: dict[Action, int] = {}
    for _ in range(n):
        action = policy.choose(obs, me, rng)
        counts[action] = counts.get(action, 0) + 1
    return counts


def test_rules_approach_when_far() -> None:
    me, opp = pair(600)
    counts = _choices(me, opp)
    assert max(counts, key=counts.get) == Action.FORWARD


def test_rules_block_when_opponent_attacks_nearby() -> None:
    me, opp = pair(90)
    opp.update(FighterInput(heavy=True), DT)
    assert opp.is_attacking
    counts = _choices(me, opp)
    assert max(counts, key=counts.get) == Action.BACK


def test_rules_use_projectile_special_from_distance() -> None:
    me = Fighter(YUKI, x=150, facing=1)
    opp = Fighter(KAGE, x=700, facing=-1)
    counts = _choices(me, opp)
    assert counts.get(Action.SPECIAL, 0) > 0


def test_rules_attack_at_close_range() -> None:
    me, opp = pair(80)
    counts = _choices(me, opp)
    attacks = sum(v for a, v in counts.items() if a.is_attack)
    assert attacks / sum(counts.values()) > 0.5
