"""Discrete high-level actions shared by AI, data logging and the ML model.

An :class:`Action` is what a player *intends* in a frame. It is translated
into a :class:`FighterInput` (the button state) relative to the direction the
fighter is facing, so "forward" always means "towards the opponent".
"""

from __future__ import annotations

from enum import Enum

from src.controllers.base import FighterInput


class Action(str, Enum):
    """Everything a fighter can decide to do."""

    IDLE = "idle"
    FORWARD = "forward"
    BACK = "back"                 # walking away - also blocks attacks
    JUMP = "jump"
    JUMP_FORWARD = "jump_forward"
    CROUCH = "crouch"
    LIGHT = "light"
    HEAVY = "heavy"
    KICK = "kick"
    SPECIAL = "special"

    @property
    def is_attack(self) -> bool:
        return self in ATTACK_ACTIONS

    @property
    def is_jump(self) -> bool:
        return self in (Action.JUMP, Action.JUMP_FORWARD)


ATTACK_ACTIONS = frozenset({Action.LIGHT, Action.HEAVY, Action.KICK, Action.SPECIAL})
ALL_ACTIONS: list[Action] = list(Action)


def action_to_input(action: Action, facing: int, first_frame: bool = True) -> FighterInput:
    """Translate an action into buttons.

    Args:
        action: The chosen action.
        facing: ``1`` if the fighter faces right, ``-1`` if left.
        first_frame: Attacks and jumps are only "pressed" on the first frame
            of an action; on later frames only movement is held.
    """
    forward_right = facing > 0
    if action == Action.FORWARD:
        return FighterInput(right=forward_right, left=not forward_right)
    if action == Action.BACK:
        return FighterInput(right=not forward_right, left=forward_right)
    if action == Action.CROUCH:
        return FighterInput(crouch=True)
    if action == Action.JUMP:
        return FighterInput(jump=first_frame)
    if action == Action.JUMP_FORWARD:
        return FighterInput(jump=first_frame, right=forward_right,
                            left=not forward_right)
    if action == Action.LIGHT:
        return FighterInput(light=first_frame)
    if action == Action.HEAVY:
        return FighterInput(heavy=first_frame)
    if action == Action.KICK:
        return FighterInput(kick=first_frame)
    if action == Action.SPECIAL:
        return FighterInput(special=first_frame)
    return FighterInput()


def input_to_action(inp: FighterInput, facing: int) -> Action:
    """Classify a button state into the most meaningful action.

    Priority mirrors the fighter's own logic: special > heavy > kick > light >
    jump > crouch > horizontal movement > idle. Used to label recorded data.
    """
    if inp.special:
        return Action.SPECIAL
    if inp.heavy:
        return Action.HEAVY
    if inp.kick:
        return Action.KICK
    if inp.light:
        return Action.LIGHT
    direction = int(inp.right) - int(inp.left)
    forward = direction != 0 and direction == facing
    backward = direction != 0 and direction == -facing
    if inp.jump:
        return Action.JUMP_FORWARD if forward else Action.JUMP
    if inp.crouch:
        return Action.CROUCH
    if forward:
        return Action.FORWARD
    if backward:
        return Action.BACK
    return Action.IDLE
