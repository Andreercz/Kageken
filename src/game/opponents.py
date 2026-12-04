"""Creating CPU controllers - shared by versus, tournament and story mode."""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.ai.model_policy import load_policy
from src.controllers.ai_controller import AIController, Policy, RuleBasedPolicy
from src.game.settings import AIMode, Difficulty

if TYPE_CHECKING:
    from src.game.settings import GameOptions


def cpu_controller(options: GameOptions, difficulty: Difficulty,
                   announce: bool = True) -> tuple[AIController, str]:
    """AI controller following the user's AI choice, plus a short label.

    ``AIMode.RULES`` forces the rule-based AI; otherwise the trained model is
    used when available (with the rule AI as fallback).
    """
    policy: Policy
    if options.ai_mode == AIMode.RULES:
        policy, description = RuleBasedPolicy(), "Regel-KI (im Menü gewählt)"
    else:
        policy, description = load_policy()
    if announce:
        print(f"[Kageken] Gegner: {description}")
    kind = "Schatten-KI" if policy.name == "model" else "Regel-KI"
    return AIController(difficulty, policy=policy), kind
