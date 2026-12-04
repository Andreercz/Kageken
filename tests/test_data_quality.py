"""Tests for data quality checks and cleaning."""

import random

import pandas as pd
import pytest

from src.ai.data_logger import CSV_COLUMNS
from src.ai.data_quality import (
    assess,
    clean,
    load_raw,
    normalize,
    run_quality_check,
    validity_violations,
)
from src.controllers.actions import Action
from src.game import settings


def valid_row(i: int = 0, action: str = "forward") -> dict[str, str]:
    """One raw (string) row exactly as the logger writes it."""
    return {
        "timestamp": "2026-12-04T18:00:00.000",
        "match_id": "m1",
        "game_version": settings.GAME_VERSION,
        "mode": "pvp",
        "round": "1",
        "frame": str(i * 6),
        "player_slot": "1",
        "character": "Kage",
        "opponent_character": "Raiko",
        "distance": "250.0",
        "height_diff": "0.0",
        "own_hp": "80.0",
        "own_max_hp": "100.0",
        "opp_hp": "90.0",
        "opp_max_hp": "120.0",
        "own_in_air": "False",
        "opp_in_air": "False",
        "opp_attacking": "False",
        "opp_blocking": "False",
        "opp_stunned": "False",
        "own_special_cooldown": "0.0",
        "opp_special_cooldown": "1.5",
        "projectile_incoming": "False",
        "projectile_distance": "960.0",
        "wall_behind": "200.0",
        "action": action,
    }


def frame_of(rows: list[dict[str, str]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=CSV_COLUMNS, dtype="string").replace({"": pd.NA})


def rows_with(n: int = 5, **changes_by_index: dict[str, str]) -> pd.DataFrame:
    rows = [valid_row(i) for i in range(n)]
    for key, changes in changes_by_index.items():
        rows[int(key.lstrip("r"))].update(changes)
    return frame_of(rows)


# --- consistency ------------------------------------------------------------------
def test_bool_formats_are_unified_and_counted() -> None:
    df = rows_with(r0={"opp_attacking": "1"}, r1={"opp_attacking": "yes"},
                   r2={"opp_attacking": "TRUE"})
    result = normalize(df)
    assert result.data["opp_attacking"].tolist()[:3] == [True, True, True]
    assert result.corrected_cells == 3


def test_action_format_is_unified() -> None:
    df = rows_with(r0={"action": " LIGHT "}, r1={"action": "Jump-Forward"})
    result = normalize(df)
    assert result.data["action"].tolist()[:2] == ["light", "jump_forward"]


def test_unparsable_numbers_become_missing_and_are_counted() -> None:
    df = rows_with(r0={"distance": "abc"})
    result = normalize(df)
    assert pd.isna(result.data.loc[0, "distance"])
    assert result.type_errors["distance"] == 1


# --- validity ---------------------------------------------------------------------
def test_validity_rules_detect_violations() -> None:
    df = normalize(rows_with(r0={"own_hp": "150"}, r1={"distance": "-5"},
                             r2={"action": "dance"})).data
    violations = validity_violations(df)
    assert violations["own_hp in 0..own_max_hp"].sum() == 1
    assert violations["distance in 0..screen width"].sum() == 1
    assert violations["action is known"].sum() == 1


def test_missing_values_are_not_counted_as_invalid() -> None:
    df = normalize(rows_with(r0={"action": ""}, r1={"distance": ""})).data
    assert sum(v.sum() for v in validity_violations(df).values()) == 0


# --- cleaning ---------------------------------------------------------------------
def test_hp_above_max_is_corrected_not_removed() -> None:
    result = clean(rows_with(r0={"own_hp": "112"}))
    assert len(result.data) == 5
    assert result.data.loc[0, "own_hp"] == 100
    assert result.log.total_corrected >= 1


def test_implausible_rows_are_removed() -> None:
    result = clean(rows_with(r0={"distance": "-30"}, r1={"action": "dance"}))
    assert len(result.data) == 3


def test_rows_with_missing_required_values_are_removed() -> None:
    result = clean(rows_with(r0={"own_hp": ""}, r1={"opp_blocking": ""}))
    assert len(result.data) == 3


def test_old_versions_are_removed() -> None:
    result = clean(rows_with(r0={"game_version": "0.0.9"}))
    assert len(result.data) == 4
    assert set(result.data["game_version"]) == {settings.GAME_VERSION}


def test_duplicates_are_removed() -> None:
    df = frame_of([valid_row(0), valid_row(0), valid_row(1)])
    result = clean(df)
    assert len(result.data) == 2


def test_cleaning_log_adds_up() -> None:
    df = rows_with(10, r0={"distance": "-1"}, r1={"game_version": "0.0.1"},
                   r2={"own_hp": ""}, r3={"own_hp": "999"})
    result = clean(df)
    assert len(df) - result.log.total_removed == len(result.data)
    for step in result.log.steps:
        assert step.rows_before - step.removed == step.rows_after


# --- assessment -------------------------------------------------------------------
def test_assessment_counts() -> None:
    df = frame_of([valid_row(0, "light"), valid_row(1, "light"),
                   valid_row(2, "kick"), valid_row(2, "kick")])
    a = assess(normalize(df).data, with_importance=False)
    assert a.rows == 4
    assert a.key_duplicates == 1
    assert a.class_counts == {"light": 2, "kick": 2}
    assert a.imbalance_ratio == pytest.approx(1.0)
    assert a.outdated_rows == 0


def test_feature_importance_needs_enough_rows() -> None:
    a = assess(normalize(rows_with(5)).data)
    assert a.feature_importance is None
    assert "zu wenige" in a.importance_note


# --- loading & full run -----------------------------------------------------------
def test_load_raw_reports_bad_lines_and_extra_columns(tmp_path) -> None:
    header = ",".join(CSV_COLUMNS + ["extra"])
    good = ",".join(valid_row(0).values()) + ",x"
    broken = "only,three,fields," + ",".join(["1"] * 40)
    (tmp_path / "a.csv").write_text("\n".join([header, good, broken]) + "\n")
    df, info = load_raw(tmp_path)
    assert len(df) == 1
    assert info.bad_lines == 1
    assert info.unexpected_columns == {"a.csv": ["extra"]}


def test_full_run_writes_report_and_cleaned_data(tmp_path) -> None:
    rng = random.Random(0)
    actions = [a.value for a in Action]
    rows = []
    for i in range(120):
        row = valid_row(i, rng.choice(actions))
        row["distance"] = str(rng.uniform(40, 700))
        rows.append(row)
    rows[0]["distance"] = "-10"
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    frame_of(rows).to_csv(raw_dir / "session.csv", index=False)

    run = run_quality_check(raw_dir, tmp_path / "report", tmp_path / "clean.csv")

    assert run.after.rows == 119
    assert (tmp_path / "clean.csv").exists()
    text = run.report_path.read_text(encoding="utf-8")
    for section in ("Completeness", "Validity", "Consistency", "Uniqueness",
                    "Timeliness", "Relevance", "Class balance",
                    "Bereinigungsprotokoll"):
        assert section in text
    for image in ("missing_values.png", "validity_violations.png",
                  "class_balance.png", "feature_importance.png"):
        assert (tmp_path / "report" / image).exists()
