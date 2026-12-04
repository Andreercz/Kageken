"""Tests for recording fights to CSV."""

import csv

from src.ai.data_logger import CSV_COLUMNS, DataLogger, summarize_window
from src.controllers.actions import Action
from src.controllers.base import NO_INPUT, FighterInput
from src.game import settings
from src.game.characters import KAGE, RAIKO
from src.game.fighter import Fighter


def fighters() -> tuple[Fighter, Fighter]:
    return Fighter(KAGE, x=300, facing=1), Fighter(RAIKO, x=600, facing=-1)


def read_rows(path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def feed(logger: DataLogger, frames: int, inputs=(NO_INPUT, NO_INPUT), pair=None) -> None:
    pair = pair or fighters()
    for frame in range(frames):
        logger.record_frame(frame, 1, pair, inputs)


# --- window summary ---------------------------------------------------------------
def test_attack_in_window_wins_over_movement() -> None:
    window = [Action.FORWARD] * 5 + [Action.KICK]
    assert summarize_window(window) == Action.KICK


def test_most_frequent_movement_wins() -> None:
    window = [Action.IDLE] * 2 + [Action.BACK] * 4
    assert summarize_window(window) == Action.BACK


def test_empty_window_is_idle() -> None:
    assert summarize_window([]) == Action.IDLE


# --- logger -----------------------------------------------------------------------
def test_logger_writes_header_and_metadata(tmp_path) -> None:
    logger = DataLogger("pvp", out_dir=tmp_path, sample_every=6)
    feed(logger, 61)
    logger.close()
    rows = read_rows(logger.path)
    assert list(rows[0].keys()) == CSV_COLUMNS
    assert {r["player_slot"] for r in rows} == {"1", "2"}
    assert all(r["game_version"] == settings.GAME_VERSION for r in rows)
    assert all(r["match_id"] == logger.match_id for r in rows)
    assert all(r["timestamp"] for r in rows)
    # 61 frames / 6 per window = 10 complete windows per player
    assert len(rows) == 20


def test_only_recorded_slots_are_written(tmp_path) -> None:
    logger = DataLogger("pvai", recorded_slots=(1,), out_dir=tmp_path)
    feed(logger, 61)
    logger.close()
    assert {r["player_slot"] for r in read_rows(logger.path)} == {"1"}


def test_short_attack_press_is_recorded(tmp_path) -> None:
    logger = DataLogger("pvp", recorded_slots=(1,), out_dir=tmp_path, sample_every=6)
    pair = fighters()
    for frame in range(13):
        press = FighterInput(heavy=True) if frame == 3 else FighterInput(right=True)
        logger.record_frame(frame, 1, pair, (press, NO_INPUT))
    logger.close()
    actions = [r["action"] for r in read_rows(logger.path)]
    assert actions == ["heavy", "forward"]


def test_frames_where_player_cannot_act_are_skipped(tmp_path) -> None:
    logger = DataLogger("pvp", recorded_slots=(1,), out_dir=tmp_path)
    p1, p2 = fighters()
    p1.take_hit(5, stun=600, knockback_dir=-1, knockback=0, blocked=False)
    feed(logger, 61, pair=(p1, p2))
    logger.close()
    assert not logger.path.exists()  # nothing usable was recorded


def test_new_match_gets_new_id(tmp_path) -> None:
    logger = DataLogger("pvp", out_dir=tmp_path)
    first = logger.match_id
    logger.start_match()
    assert logger.match_id != first


def test_open_window_is_dropped_at_round_end(tmp_path) -> None:
    logger = DataLogger("pvp", recorded_slots=(1,), out_dir=tmp_path, sample_every=6)
    feed(logger, 4)
    logger.end_round()
    logger.close()
    assert not logger.path.exists()
