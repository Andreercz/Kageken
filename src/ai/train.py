"""Train the shadow AI model (CRISP-DM: *Modeling*).

Trains a scikit-learn classifier that predicts the player's action from the
game state and saves it together with its metadata as one file.

Usage::

    python -m src.ai.train [--model forest|tree]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.tree import DecisionTreeClassifier

from src.ai.data_logger import LABEL_COLUMN
from src.ai.data_preparation import SUMMARY_FILE, TRAIN_FILE, build_features
from src.ai.features import MODEL_FEATURES
from src.game import settings

MODEL_FILE: Path = settings.MODELS_DIR / "kageken_model.joblib"
MODEL_INFO_FILE: Path = settings.MODELS_DIR / "model_info.json"


@dataclass
class ModelBundle:
    """A trained model plus everything needed to use it safely."""

    model: Any
    features: list[str]
    classes: list[str]
    game_version: str
    model_type: str
    trained_at: str
    train_rows: int
    # Class shares of the real (unbalanced) training data and of the
    # balanced data the model saw. Used to restore the player's real action
    # mix in the game (prior correction).
    real_priors: dict[str, float] = field(default_factory=dict)
    balanced_priors: dict[str, float] = field(default_factory=dict)

    def info(self) -> dict[str, Any]:
        return {
            "features": self.features,
            "classes": self.classes,
            "game_version": self.game_version,
            "model_type": self.model_type,
            "trained_at": self.trained_at,
            "train_rows": self.train_rows,
            "real_priors": self.real_priors,
            "balanced_priors": self.balanced_priors,
        }


def make_model(kind: str, seed: int = 0) -> Any:
    """Create an untrained classifier.

    The forest is kept small (100 trees, depth 12) so that a prediction
    takes only a few milliseconds during the game.
    """
    if kind == "tree":
        return DecisionTreeClassifier(max_depth=10, min_samples_leaf=5,
                                      random_state=seed)
    if kind == "forest":
        return RandomForestClassifier(n_estimators=100, max_depth=12,
                                      min_samples_leaf=3, random_state=seed,
                                      n_jobs=-1)
    raise ValueError(f"unknown model type: {kind}")


def _shares(counts: dict[str, int]) -> dict[str, float]:
    total = sum(counts.values())
    return {k: v / total for k, v in counts.items()} if total else {}


def load_real_counts(train_file: Path) -> dict[str, int]:
    """Class counts before balancing, from the preparation summary."""
    summary = train_file.with_name(SUMMARY_FILE.name)
    if not summary.exists():
        return {}
    data = json.loads(summary.read_text(encoding="utf-8"))
    return {k: int(v) for k, v in data.get("train_class_counts_before", {}).items()}


def train(train_file: Path = TRAIN_FILE, kind: str = "forest",
          model_file: Path = MODEL_FILE, seed: int = 0) -> ModelBundle:
    """Fit the model on the (balanced) training data and save it."""
    data = pd.read_csv(train_file)
    x = build_features(data).to_numpy()
    y = data[LABEL_COLUMN].astype(str).to_numpy()

    model = make_model(kind, seed)
    model.fit(x, y)
    if hasattr(model, "n_jobs"):
        model.n_jobs = 1  # single-row predictions in the game are faster

    bundle = ModelBundle(
        model=model,
        features=list(MODEL_FEATURES),
        classes=[str(c) for c in model.classes_],
        game_version=settings.GAME_VERSION,
        model_type=kind,
        trained_at=datetime.now().isoformat(timespec="seconds"),
        train_rows=len(data),
        real_priors=_shares(load_real_counts(train_file)),
        balanced_priors=_shares(
            {str(k): int(v) for k, v in data[LABEL_COLUMN].value_counts().items()}),
    )
    model_file.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, model_file)
    model_file.with_name(MODEL_INFO_FILE.name).write_text(
        json.dumps(bundle.info(), indent=2), encoding="utf-8")
    return bundle


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Train the Kageken AI model")
    parser.add_argument("--model", choices=["forest", "tree"], default="forest")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    bundle = train(kind=args.model, seed=args.seed)
    print(f"Modell ({bundle.model_type}) trainiert auf {bundle.train_rows} Zeilen, "
          f"Klassen: {', '.join(bundle.classes)}")
    print(f"Gespeichert: {MODEL_FILE}")


if __name__ == "__main__":
    main()
