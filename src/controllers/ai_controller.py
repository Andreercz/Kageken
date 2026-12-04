"""AI controller: chooses actions with a policy and presses buttons like a human.

Architecture
------------
* A :class:`Policy` looks at an :class:`~src.ai.features.Observation` and
  returns an :class:`~src.controllers.actions.Action`.
* :class:`RuleBasedPolicy` is the hand-written fallback (step 5). A trained
  model policy is plugged in later (step 7).
* :class:`AIController` adds human limitations on top of any policy:
  reaction time (it sees the game state a few frames late), a limited
  decision rate and a share of random/wrong actions. These three values
  define the difficulty.
* The result is always a plain :class:`FighterInput`; the AI has no
  special privileges over a human player.
"""

from __future__ import annotations

import random
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from src.ai.features import Observation, observe
from src.controllers.actions import ALL_ACTIONS, Action, action_to_input
from src.controllers.base import NO_INPUT, Controller, FighterInput
from src.game.attacks import BASIC_ATTACKS, AttackData, AttackType
from src.game.settings import Difficulty

if TYPE_CHECKING:
    from src.game.fighter import Fighter
    from src.game.projectile import Projectile

AVERAGE_HALF_WIDTH = 30.0   # rough half body width of an opponent (px)


class World(Protocol):
    """Anything that exposes the projectiles currently flying around."""

    @property
    def projectiles(self) -> Sequence[Projectile]:
        """Projectiles currently flying (read-only view)."""


# =============================================================================
# Difficulty
# =============================================================================
@dataclass(frozen=True)
class DifficultyProfile:
    """Human-like limitations of the AI.

    Attributes:
        reaction_frames: How many frames old the game state is that the AI
            reacts to (60 frames = 1 second).
        decision_frames: Frames between two decisions (an action is held
            for this long).
        mistake_rate: Probability that a decision is replaced by a random
            action.
    """

    reaction_frames: int
    decision_frames: int
    mistake_rate: float


DIFFICULTY_PROFILES: dict[Difficulty, DifficultyProfile] = {
    Difficulty.EASY: DifficultyProfile(reaction_frames=22, decision_frames=14,
                                       mistake_rate=0.35),
    Difficulty.MEDIUM: DifficultyProfile(reaction_frames=13, decision_frames=9,
                                         mistake_rate=0.15),
    Difficulty.HARD: DifficultyProfile(reaction_frames=6, decision_frames=5,
                                       mistake_rate=0.04),
}


# =============================================================================
# Policies
# =============================================================================
class Policy(ABC):
    """Maps an observation to an action."""

    name: str = "policy"

    @abstractmethod
    def choose(self, obs: Observation, me: Fighter, rng: random.Random) -> Action:
        """Return the action to perform."""


def attack_range(me: Fighter, attack: AttackData) -> float:
    """Centre-to-centre distance at which ``attack`` (melee) still connects."""
    return me.stats.width / 2 + attack.reach + AVERAGE_HALF_WIDTH


def weighted(rng: random.Random, options: Mapping[Action, float]) -> Action:
    """Pick an action according to the given weights."""
    actions = list(options)
    return rng.choices(actions, weights=[options[a] for a in actions], k=1)[0]


class RuleBasedPolicy(Policy):
    """Hand-written fighting game logic (fallback when no model exists)."""

    name = "rules"

    def choose(self, obs: Observation, me: Fighter, rng: random.Random) -> Action:
        light_r = attack_range(me, BASIC_ATTACKS[AttackType.LIGHT])
        kick_r = attack_range(me, BASIC_ATTACKS[AttackType.KICK])
        special = me.stats.special
        d = obs.distance

        # 1. In the air: attack if close, otherwise just drift.
        if obs.own_in_air:
            return Action.KICK if d < kick_r else Action.IDLE

        # 2. Projectile coming: block or jump over it.
        if obs.projectile_incoming and obs.projectile_distance < 220:
            return weighted(rng, {Action.BACK: 70, Action.JUMP_FORWARD: 30})

        # 3. Opponent is attacking nearby: defend.
        if obs.opp_attacking and d < 190:
            return weighted(rng, {Action.BACK: 85, Action.CROUCH: 15})

        # 4. Opponent jumps in: anti-air.
        if obs.opp_in_air and obs.height_diff > 40 and d < 170:
            if special.rise > 0 and obs.special_ready:
                return Action.SPECIAL
            return weighted(rng, {Action.HEAVY: 50, Action.BACK: 50})

        # 5. Opponent is stunned and close: keep the pressure.
        if obs.opp_stunned and d < light_r:
            return weighted(rng, {Action.LIGHT: 60, Action.KICK: 40})

        # 6. Special attack when it fits the situation.
        if obs.special_ready and self._special_fits(special, me, d):
            if rng.random() < 0.7:
                return Action.SPECIAL

        cornered = obs.wall_behind < 40
        losing = obs.own_hp_ratio < 0.3 and obs.own_hp_ratio < obs.opp_hp_ratio

        # 7. Close range.
        if d < light_r:
            options = {Action.LIGHT: 35, Action.HEAVY: 20, Action.KICK: 20,
                       Action.BACK: 10, Action.IDLE: 5}
            if obs.opp_blocking:          # don't hammer into a block
                options.update({Action.IDLE: 20, Action.BACK: 20})
            if cornered:
                options[Action.JUMP_FORWARD] = 20
            return weighted(rng, options)

        # 8. Mid range: poke with kicks or step in.
        if d < kick_r:
            options = {Action.KICK: 45, Action.FORWARD: 35, Action.BACK: 10,
                       Action.HEAVY: 10}
            if losing:
                options[Action.BACK] = 30
            return weighted(rng, options)

        # 9. Far away: approach.
        options = {Action.FORWARD: 70, Action.JUMP_FORWARD: 15, Action.IDLE: 15}
        if losing:
            options.update({Action.BACK: 25, Action.IDLE: 25})
        return weighted(rng, options)

    @staticmethod
    def _special_fits(special: AttackData, me: Fighter, distance: float) -> bool:
        """Is the distance right for this character's special attack?"""
        if special.projectile is not None:
            return distance > 220
        if special.rise > 0:
            return distance < attack_range(me, special)  # close-range launcher
        if special.lunge > 0:
            travel = special.lunge * (special.startup + special.active) / 60
            return 100 < distance < attack_range(me, special) + travel
        return distance < attack_range(me, special)


# =============================================================================
# Controller
# =============================================================================
class AIController(Controller):
    """Computer opponent that drives a fighter through normal inputs."""

    def __init__(
        self,
        difficulty: Difficulty = Difficulty.MEDIUM,
        policy: Policy | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self.difficulty = difficulty
        self.profile = DIFFICULTY_PROFILES[difficulty]
        self.policy = policy or RuleBasedPolicy()
        self.rng = rng or random.Random()
        self.fighter: Fighter | None = None
        self.opponent: Fighter | None = None
        self.world: World | None = None
        self.reset()

    def bind(self, fighter: Fighter, opponent: Fighter,
             world: World | None = None) -> None:
        self.fighter = fighter
        self.opponent = opponent
        self.world = world

    def reset(self) -> None:
        self._history: deque[Observation] = deque(
            maxlen=self.profile.reaction_frames + 1
        )
        self.current_action = Action.IDLE
        self._first_frame = False
        self._frames_until_decision = 0
        self.last_was_mistake = False

    # --------------------------------------------------------------- decision
    def perceived_observation(self) -> Observation | None:
        """The (delayed) game state the AI reacts to."""
        return self._history[0] if self._history else None

    def _decide(self, obs: Observation) -> Action:
        assert self.fighter is not None
        if self.rng.random() < self.profile.mistake_rate:
            self.last_was_mistake = True
            return self.rng.choice(ALL_ACTIONS)
        self.last_was_mistake = False
        return self.policy.choose(obs, self.fighter, self.rng)

    def get_input(self) -> FighterInput:
        if self.fighter is None or self.opponent is None:
            return NO_INPUT
        projectiles = self.world.projectiles if self.world is not None else ()
        self._history.append(observe(self.fighter, self.opponent, projectiles))

        self._frames_until_decision -= 1
        if self._frames_until_decision <= 0:
            perceived = self.perceived_observation()
            assert perceived is not None
            self.current_action = self._decide(perceived)
            self._first_frame = True
            jitter = self.rng.randint(0, 2)
            self._frames_until_decision = self.profile.decision_frames + jitter

        inp = action_to_input(self.current_action, self.fighter.facing,
                              first_frame=self._first_frame)
        self._first_frame = False
        return inp
