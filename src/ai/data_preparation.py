"""Prepare cleaned data for training (CRISP-DM: *Data Preparation*).

Steps
-----
1. Load ``data/processed/cleaned.csv`` (created by :mod:`src.ai.data_quality`;
   it is created automatically if missing).
2. Select rows: by default only *real* player data - simulated demo data
   (``mode == "sim"``) is excluded unless ``include_sim=True``.
3. Split into train/test **by match**: all rows of one match end up in the
   same set. Rows of one match are very similar, so a random row split would
   leak information and make the test accuracy look better than it is.
4. Balance the **training set only**: frequent actions are undersampled,
   rare actions are oversampled (both towards the median class size). The
   test set keeps the real distribution.
5. Save ``train.csv``, ``test.csv`` and ``preparation_summary.json``.

Usage::

    python -m src.ai.data_preparation [--include-sim]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd
from sklearn.model_selection import GroupShuffleSplit, train_test_split

from src.ai.data_logger import LABEL_COLUMN
from src.ai.data_quality import CLEANED_FILE, PROCESSED_DIR, run_quality_check
from src.ai.features import MODEL_FEATURES

TRAIN_FILE: Path = PROCESSED_DIR / "train.csv"
TEST_FILE: Path = PROCESSED_DIR / "test.csv"
SUMMARY_FILE: Path = PROCESSED_DIR / "preparation_summary.json"

TEST_SIZE = 0.25
MIN_ROWS = 40
OVERSAMPLE_FLOOR = 0.5   # rare classes are raised to 50 % of the median size


class NotEnoughDataError(RuntimeError):
    """Raised when there is too little data to train a model."""


@dataclass
class PreparationSummary:
    rows_total: int
    rows_used: int
    excluded_sim_rows: int
    matches: int
    split: str
    train_rows_before_balancing: int
    train_rows: int
    test_rows: int
    train_class_counts_before: dict[str, int]
    train_class_counts_after: dict[str, int]
    test_class_counts: dict[str, int]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Numeric model features (same definition as in the game)."""
    out = pd.DataFrame(index=df.index)
    out["distance"] = df["distance"].astype(float)
    out["height_diff"] = df["height_diff"].astype(float)
    out["own_hp_ratio"] = df["own_hp"].astype(float) / df["own_max_hp"].astype(float)
    out["opp_hp_ratio"] = df["opp_hp"].astype(float) / df["opp_max_hp"].astype(float)
    for column in ("own_in_air", "opp_in_air", "opp_attacking", "opp_blocking",
                   "opp_stunned", "projectile_incoming"):
        out[column] = df[column].map(
            lambda v: str(v).strip().lower() in ("true", "1", "1.0")
        ).astype(float)
    for column in ("own_special_cooldown", "opp_special_cooldown",
                   "projectile_distance", "wall_behind"):
        out[column] = df[column].astype(float)
    return out[MODEL_FEATURES]


def split_by_match(df: pd.DataFrame, test_size: float = TEST_SIZE,
                   seed: int = 0) -> tuple[pd.DataFrame, pd.DataFrame, str]:
    """Split so that no match appears in both train and test.

    Falls back to a stratified row split if there are fewer than 4 matches
    (and says so in the returned description).
    """
    matches = df["match_id"].nunique()
    if matches >= 4:
        splitter = GroupShuffleSplit(n_splits=1, test_size=test_size,
                                     random_state=seed)
        train_idx, test_idx = next(splitter.split(df, groups=df["match_id"]))
        return df.iloc[train_idx], df.iloc[test_idx], "nach Match (GroupShuffleSplit)"

    counts = df[LABEL_COLUMN].value_counts()
    stratify = df[LABEL_COLUMN] if counts.min() >= 2 else None
    train, test = train_test_split(df, test_size=test_size, random_state=seed,
                                   stratify=stratify)
    return train, test, "zufällig nach Zeilen (zu wenige Matches für Match-Split)"


def balance(train: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    """Under-/oversample every class towards the median class size."""
    counts = train[LABEL_COLUMN].value_counts()
    target = int(counts.median())
    floor = max(1, int(target * OVERSAMPLE_FLOOR))
    parts = []
    for label, count in counts.items():
        group = train[train[LABEL_COLUMN] == label]
        if count > target:
            group = group.sample(n=target, random_state=seed)
        elif count < floor:
            group = group.sample(n=floor, replace=True, random_state=seed)
        parts.append(group)
    return pd.concat(parts).sample(frac=1.0, random_state=seed).reset_index(drop=True)


def prepare(cleaned_file: Path = CLEANED_FILE, out_dir: Path = PROCESSED_DIR,
            include_sim: bool = False, seed: int = 0) -> PreparationSummary:
    """Run all preparation steps and write train/test files."""
    if not cleaned_file.exists():
        run_quality_check(cleaned_file=cleaned_file)
    df = pd.read_csv(cleaned_file)
    total = len(df)

    sim_mask = df["mode"].astype(str) == "sim"
    excluded = 0 if include_sim else int(sim_mask.sum())
    if not include_sim:
        df = df[~sim_mask]
    if len(df) < MIN_ROWS:
        hint = (" Es gibt nur Demo-Daten - mit --include-sim trotzdem trainieren."
                if excluded else " Bitte mehr Kämpfe aufzeichnen.")
        raise NotEnoughDataError(f"Nur {len(df)} verwendbare Zeilen "
                                 f"(mindestens {MIN_ROWS}).{hint}")
    if df[LABEL_COLUMN].nunique() < 2:
        raise NotEnoughDataError("Es gibt nur eine Aktionsklasse.")

    train, test, split_desc = split_by_match(df, seed=seed)
    train_balanced = balance(train, seed=seed)

    out_dir.mkdir(parents=True, exist_ok=True)
    train_balanced.to_csv(out_dir / TRAIN_FILE.name, index=False)
    test.to_csv(out_dir / TEST_FILE.name, index=False)

    summary = PreparationSummary(
        rows_total=total,
        rows_used=len(df),
        excluded_sim_rows=excluded,
        matches=int(df["match_id"].nunique()),
        split=split_desc,
        train_rows_before_balancing=len(train),
        train_rows=len(train_balanced),
        test_rows=len(test),
        train_class_counts_before={k: int(v) for k, v in
                                   train[LABEL_COLUMN].value_counts().items()},
        train_class_counts_after={k: int(v) for k, v in
                                  train_balanced[LABEL_COLUMN].value_counts().items()},
        test_class_counts={k: int(v) for k, v in
                           test[LABEL_COLUMN].value_counts().items()},
    )
    (out_dir / SUMMARY_FILE.name).write_text(
        json.dumps(asdict(summary), indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Kageken data preparation")
    parser.add_argument("--include-sim", action="store_true",
                        help="also use simulated demo data (mode == sim)")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    s = prepare(include_sim=args.include_sim, seed=args.seed)
    print(f"Verwendet: {s.rows_used} von {s.rows_total} Zeilen "
          f"({s.excluded_sim_rows} Demo-Zeilen ausgeschlossen), {s.matches} Matches")
    print(f"Split: {s.split}")
    print(f"Train: {s.train_rows_before_balancing} -> {s.train_rows} (ausbalanciert), "
          f"Test: {s.test_rows}")
    print("Klassen Train vorher :", s.train_class_counts_before)
    print("Klassen Train nachher:", s.train_class_counts_after)


if __name__ == "__main__":
    main()
