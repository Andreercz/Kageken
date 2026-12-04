"""Tests for data preparation, training, evaluation and the model policy."""

import random

import joblib
import numpy as np
import pandas as pd
import pytest

from src.ai.data_logger import LABEL_COLUMN, DataLogger
from src.ai.data_preparation import (
    NotEnoughDataError,
    balance,
    build_features,
    prepare,
    split_by_match,
)
from src.ai.data_quality import run_quality_check
from src.ai.evaluate import evaluate
from src.ai.features import model_feature_vector, observe
from src.ai.generate_demo_data import simulate
from src.ai.model_policy import ModelPolicy, load_policy
from src.ai.train import train
from src.controllers.actions import Action
from src.controllers.ai_controller import AIController, RuleBasedPolicy
from src.controllers.base import FighterInput
from src.game import settings
from src.game.characters import KAGE, RAIKO, YUKI
from src.game.fighter import Fighter


# --- shared pipeline fixture --------------------------------------------------------
@pytest.fixture(scope="module")
def pipeline(tmp_path_factory) -> dict:
    """Simulate a few matches and run quality -> prepare -> train once."""
    root = tmp_path_factory.mktemp("pipeline")
    raw = root / "raw"
    simulate(8, raw, seed=3)
    run_quality_check(raw, root / "dq", root / "cleaned.csv")
    summary = prepare(root / "cleaned.csv", root, include_sim=True)
    bundle = train(root / "train.csv", "forest", root / "model.joblib")
    return {"root": root, "summary": summary, "bundle": bundle}


# --- feature consistency ------------------------------------------------------------
def test_training_features_equal_game_features(tmp_path) -> None:
    """The CSV round trip must give exactly the vector the game uses."""
    me, opp = Fighter(YUKI, x=300, facing=1), Fighter(RAIKO, x=520, facing=-1)
    opp.hp = 61.5
    opp.update(FighterInput(heavy=True), 1 / 60)
    me.special_cooldown = 1.25
    logger = DataLogger("pvp", recorded_slots=(1,), out_dir=tmp_path, sample_every=2)
    for frame in range(3):
        logger.record_frame(frame, 1, (me, opp), (FighterInput(), FighterInput()))
    logger.close()
    row = pd.read_csv(logger.path)
    from_csv = build_features(row).iloc[0].to_numpy()
    in_game = np.array(model_feature_vector(observe(me, opp)))
    assert from_csv == pytest.approx(in_game, abs=1e-3)


# --- preparation --------------------------------------------------------------------
def test_split_keeps_matches_separate(pipeline) -> None:
    root = pipeline["root"]
    df = pd.read_csv(root / "cleaned.csv")
    train_df, test_df, how = split_by_match(df)
    assert "Match" in how
    assert set(train_df.match_id).isdisjoint(set(test_df.match_id))
    assert len(train_df) + len(test_df) == len(df)


def test_balancing_reduces_imbalance() -> None:
    df = pd.DataFrame({LABEL_COLUMN: ["a"] * 100 + ["b"] * 30 + ["c"] * 4,
                       "x": range(134)})
    balanced = balance(df)
    counts = balanced[LABEL_COLUMN].value_counts()
    assert counts["a"] == 30          # undersampled to the median
    assert counts["c"] == 15          # oversampled to half the median
    assert counts.max() / counts.min() < 100 / 4


def test_test_set_is_not_balanced(pipeline) -> None:
    s = pipeline["summary"]
    assert s.test_rows > 0
    assert s.train_rows != s.train_rows_before_balancing
    test = pd.read_csv(pipeline["root"] / "test.csv")
    assert test[LABEL_COLUMN].value_counts().to_dict() == s.test_class_counts


def test_sim_data_is_excluded_by_default(pipeline, tmp_path) -> None:
    with pytest.raises(NotEnoughDataError, match="include-sim"):
        prepare(pipeline["root"] / "cleaned.csv", tmp_path)


# --- training & loading -------------------------------------------------------------
def test_model_bundle_contents(pipeline) -> None:
    bundle = pipeline["bundle"]
    assert bundle.game_version == settings.GAME_VERSION
    assert set(bundle.classes) <= {a.value for a in Action}
    assert sum(bundle.real_priors.values()) == pytest.approx(1.0)
    assert (pipeline["root"] / "model_info.json").exists()


def test_load_policy_uses_model(pipeline) -> None:
    policy, description = load_policy(pipeline["root"] / "model.joblib")
    assert isinstance(policy, ModelPolicy)
    assert "Modell" in description


def test_missing_model_falls_back_to_rules(tmp_path) -> None:
    policy, description = load_policy(tmp_path / "nope.joblib")
    assert isinstance(policy, RuleBasedPolicy)
    assert "kein Modell" in description


def test_broken_model_falls_back_to_rules(tmp_path) -> None:
    path = tmp_path / "broken.joblib"
    path.write_bytes(b"not a model")
    policy, _ = load_policy(path)
    assert isinstance(policy, RuleBasedPolicy)


def test_outdated_model_falls_back_to_rules(pipeline, tmp_path) -> None:
    bundle = joblib.load(pipeline["root"] / "model.joblib")
    bundle.game_version = "0.0.1"
    path = tmp_path / "old.joblib"
    joblib.dump(bundle, path)
    policy, description = load_policy(path)
    assert isinstance(policy, RuleBasedPolicy)
    assert "0.0.1" in description


# --- model policy -------------------------------------------------------------------
def test_model_policy_returns_valid_actions(pipeline) -> None:
    policy = ModelPolicy(pipeline["bundle"])
    me, opp = Fighter(KAGE, x=300, facing=1), Fighter(KAGE, x=420, facing=-1)
    proba = policy.probabilities(observe(me, opp))
    assert sum(proba.values()) == pytest.approx(1.0)
    rng = random.Random(0)
    for _ in range(50):
        assert isinstance(policy.choose(observe(me, opp), me, rng), Action)


def test_model_policy_never_presses_special_on_cooldown(pipeline) -> None:
    policy = ModelPolicy(pipeline["bundle"])
    me, opp = Fighter(KAGE, x=300, facing=1), Fighter(KAGE, x=700, facing=-1)
    me.special_cooldown = 3.0
    rng = random.Random(0)
    obs = observe(me, opp)
    assert all(policy.choose(obs, me, rng) != Action.SPECIAL for _ in range(300))


def test_ai_with_model_plays_full_match(pipeline) -> None:
    from src.game.fight_scene import FightScene
    from src.game.game import Game
    from src.game.result_scene import ResultScene
    from src.game.settings import Difficulty

    policy, _ = load_policy(pipeline["root"] / "model.joblib")
    app = Game()
    fight = FightScene(app, KAGE, RAIKO,
                       AIController(Difficulty.HARD, policy=policy, rng=random.Random(1)),
                       AIController(Difficulty.EASY, rng=random.Random(2)))
    app.change_scene(fight)
    for _ in range(60 * 60 * 4):
        fight.update(1 / 60)
        if isinstance(app.scene, ResultScene):
            break
    assert fight.rounds.is_match_over


# --- evaluation ---------------------------------------------------------------------
def test_evaluation_writes_report(pipeline) -> None:
    root = pipeline["root"]
    result = evaluate(root / "model.joblib", root / "test.csv", root / "eval")
    assert 0.0 <= result.accuracy <= 1.0
    assert 0.0 <= result.balanced_accuracy <= 1.0
    assert result.confusion.sum() == result.test_rows
    for name in ("confusion_matrix.png", "f1_per_class.png",
                 "model_feature_importance.png", "metrics.json",
                 "evaluation_report.md"):
        assert (root / "eval" / name).exists()
    text = result.report_path.read_text(encoding="utf-8")
    assert "Accuracy" in text and "Confusion Matrix" in text
