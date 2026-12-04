"""Use the trained model inside the game (CRISP-DM: *Deployment*).

:class:`ModelPolicy` predicts action probabilities for the current
observation and *samples* an action from them. Sampling (instead of always
taking the most likely action) reproduces the player's mix of actions - the
AI becomes a shadow of the player's style.

:func:`load_policy` returns the model policy if a valid model for the current
game version exists, otherwise the rule-based fallback.
"""

from __future__ import annotations

import random
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from src.ai.features import MODEL_FEATURES, Observation, model_feature_vector
from src.controllers.actions import Action
from src.controllers.ai_controller import Policy, RuleBasedPolicy
from src.game import settings

if TYPE_CHECKING:
    from src.ai.train import ModelBundle
    from src.game.fighter import Fighter

DEFAULT_MODEL_FILE: Path = settings.MODELS_DIR / "kageken_model.joblib"


TEMPERATURE = 0.7  # < 1 favours likely actions a bit, keeps the mix


class ModelPolicy(Policy):
    """Chooses actions with the trained classifier."""

    name = "model"

    def __init__(self, bundle: ModelBundle, temperature: float = TEMPERATURE) -> None:
        self.bundle = bundle
        self.model = bundle.model
        self.temperature = temperature
        self.actions = [Action(c) for c in bundle.classes]
        # Prior correction: the model was trained on balanced data, so it
        # over-estimates rare actions. Re-weighting with real/balanced class
        # shares restores the player's real action mix.
        real = getattr(bundle, "real_priors", {}) or {}
        balanced = getattr(bundle, "balanced_priors", {}) or {}
        self.correction = np.array([
            (real.get(c, 0.0) / balanced[c]) if real and balanced.get(c) else 1.0
            for c in bundle.classes
        ])

    def probabilities(self, obs: Observation) -> dict[Action, float]:
        """Action probabilities for the player's real style (prior-corrected)."""
        x = np.asarray([model_feature_vector(obs)], dtype=float)
        proba = self.model.predict_proba(x)[0] * self.correction
        total = proba.sum()
        if total <= 0:
            proba = np.full(len(self.actions), 1.0 / len(self.actions))
        else:
            proba = proba / total
        return dict(zip(self.actions, proba, strict=True))

    def choose(self, obs: Observation, me: Fighter, rng: random.Random) -> Action:
        proba = self.probabilities(obs)
        if not obs.special_ready:
            proba[Action.SPECIAL] = 0.0  # visible cooldown: pressing is pointless
        weights = [p ** (1.0 / self.temperature) for p in proba.values()]
        if sum(weights) <= 0:
            return Action.IDLE
        return rng.choices(list(proba), weights=weights, k=1)[0]


_cache: dict[tuple[str, float], ModelBundle | None] = {}


def load_bundle(path: Path = DEFAULT_MODEL_FILE) -> tuple[ModelBundle | None, str]:
    """Load a model file. Returns ``(bundle, reason)``; bundle is None on failure."""
    if not path.exists():
        return None, "kein Modell vorhanden"
    key = (str(path), path.stat().st_mtime)
    if key not in _cache:
        try:
            import joblib

            _cache[key] = joblib.load(path)
        except Exception as error:  # noqa: BLE001 - any broken file -> fallback
            print(f"[Kageken] Modell konnte nicht geladen werden: {error}")
            _cache[key] = None
    bundle = _cache[key]
    if bundle is None:
        return None, "Modelldatei defekt"
    if bundle.game_version != settings.GAME_VERSION:
        return None, (f"Modell für Version {bundle.game_version}, "
                      f"Spiel ist {settings.GAME_VERSION}")
    if list(bundle.features) != MODEL_FEATURES:
        return None, "Modell nutzt andere Features"
    try:
        [Action(c) for c in bundle.classes]
    except ValueError:
        return None, "Modell kennt unbekannte Aktionen"
    return bundle, ""


def load_policy(path: Path = DEFAULT_MODEL_FILE) -> tuple[Policy, str]:
    """Return ``(policy, description)`` - the model if usable, else the rules."""
    bundle, reason = load_bundle(path)
    if bundle is None:
        return RuleBasedPolicy(), f"Regel-KI ({reason})"
    return ModelPolicy(bundle), "Schatten-KI (trainiertes Modell)"
