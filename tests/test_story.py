"""Tests for story levels, progress (unlocking, save/load) and the story screens."""

from __future__ import annotations

import json
import random

import pygame
import pytest

from src.game.characters import KAGE, ROSTER
from src.game.game import Game
from src.game.settings import GameOptions
from src.game.wave_fight import WaveFightScene, WaveResult
from src.story import progress as progress_module
from src.story.levels import LEVELS, build_waves, get_level, parse_waves, scale_enemy
from src.story.progress import LEVEL_COUNT, StoryProgress
from src.story.stars import STAR_RULES, StarRules, calculate_stars, criteria, time_limit


# --- levels -----------------------------------------------------------------------------
def test_there_are_30_numbered_levels() -> None:
    assert len(LEVELS) == LEVEL_COUNT == 30
    assert [lv.number for lv in LEVELS] == list(range(1, 31))
    assert len({lv.name for lv in LEVELS}) == 30


def test_level_one_is_one_enemy_left_and_one_right() -> None:
    level = get_level(1)
    assert level.wave_count == 1
    assert (level.waves[0].left, level.waves[0].right) == (1, 1)


def test_levels_get_harder() -> None:
    first, last = LEVELS[0], LEVELS[-1]
    assert last.enemy_count > first.enemy_count
    assert last.wave_count > first.wave_count
    assert last.hp > first.hp and last.dmg > first.dmg
    assert all(b.hp >= a.hp and b.dmg >= a.dmg for a, b in zip(LEVELS, LEVELS[1:], strict=False))


def test_parse_waves_and_invalid_level() -> None:
    waves = parse_waves("1+1 2+0")
    assert [(w.left, w.right) for w in waves] == [(1, 1), (2, 0)]
    with pytest.raises(ValueError):
        get_level(31)


def test_build_waves_scales_enemies() -> None:
    level = get_level(3)
    waves = build_waves(level, random.Random(1))
    assert [len(w) for w in waves] == [w.count for w in level.waves]
    for wave, definition in zip(waves, level.waves, strict=True):
        assert sum(e.side.value == "left" for e in wave) == definition.left
    enemy = scale_enemy(KAGE, 0.5, 0.8)
    assert enemy.max_hp == round(KAGE.max_hp * 0.5)
    assert enemy.damage_mult == pytest.approx(KAGE.damage_mult * 0.8)
    assert enemy.name == KAGE.name and KAGE.max_hp == ROSTER[0].max_hp   # original untouched


# --- unlocking --------------------------------------------------------------------------
def test_only_level_one_is_open_at_the_start() -> None:
    p = StoryProgress()
    assert p.is_unlocked(1) and not p.is_unlocked(2)
    assert p.total_stars == 0 and p.cleared_count == 0


def test_winning_unlocks_the_next_level() -> None:
    p = StoryProgress()
    assert p.record_win(1) is True
    assert p.is_unlocked(2) and not p.is_unlocked(3)
    assert p.record_win(1) is False              # replaying does not unlock more
    assert p.unlocked == 2


def test_locked_level_cannot_be_recorded() -> None:
    with pytest.raises(ValueError):
        StoryProgress().record_win(5)


def test_last_level_does_not_unlock_beyond_30() -> None:
    p = StoryProgress(unlocked=30)
    assert p.record_win(30) is False
    assert p.unlocked == 30


def test_best_stars_are_kept() -> None:
    p = StoryProgress()
    p.record_win(1, stars=2)
    p.record_win(1, stars=1)
    assert p.stars_for(1) == 2
    p.record_win(1, stars=3)
    assert p.stars_for(1) == 3 and p.total_stars == 3


def test_reset_locks_everything_again() -> None:
    p = StoryProgress(unlocked=7, stars={1: 3, 2: 1})
    p.reset()
    assert p == StoryProgress()


# --- save / load ------------------------------------------------------------------------
def test_save_and_load_round_trip(tmp_path) -> None:
    path = tmp_path / "save.json"
    p = StoryProgress()
    for level in (1, 2, 3):
        p.record_win(level, stars=level)
    p.save(path)
    assert json.loads(path.read_text())["unlocked"] == 4
    assert StoryProgress.load(path) == p


def test_missing_or_broken_file_means_fresh_start(tmp_path) -> None:
    assert StoryProgress.load(tmp_path / "missing.json") == StoryProgress()
    broken = tmp_path / "broken.json"
    broken.write_text("{ not json", encoding="utf-8")
    assert StoryProgress.load(broken) == StoryProgress()


def test_invalid_values_are_ignored(tmp_path) -> None:
    path = tmp_path / "odd.json"
    path.write_text(json.dumps({"unlocked": 99, "stars": {"1": 5, "x": 2, "2": -1,
                                                          "3": True}}))
    p = StoryProgress.load(path)
    assert p.unlocked == 30
    assert p.stars == {1: 3}


def test_default_path_is_patched_in_tests(tmp_path) -> None:
    StoryProgress(unlocked=2).save()
    assert progress_module.PROGRESS_FILE.parent == tmp_path
    assert StoryProgress.load().unlocked == 2


# --- screens ----------------------------------------------------------------------------
@pytest.fixture()
def app() -> Game:
    game = Game()
    game.options = GameOptions(record_fights=False)
    game.story = StoryProgress()
    return game


def key(scene, code: int) -> None:  # noqa: ANN001
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code, mod=0, unicode=""))


def test_menu_opens_story_and_locked_levels_do_nothing(app: Game) -> None:
    from src.game.menu import MainMenuScene
    from src.story.story_scenes import LevelSelectScene

    menu = MainMenuScene(app)
    app.change_scene(menu)
    key(menu, pygame.K_RETURN)
    select = app.scene
    assert isinstance(select, LevelSelectScene)
    key(select, pygame.K_RIGHT)                   # level 2 is locked
    key(select, pygame.K_RETURN)
    assert app.scene is select and select.locked_flash > 0
    select.update(1 / 60)
    select.draw(app.screen)
    key(select, pygame.K_ESCAPE)
    assert isinstance(app.scene, MainMenuScene)


def test_reset_needs_confirmation(app: Game) -> None:
    from src.story.story_scenes import LevelSelectScene

    app.story = StoryProgress(unlocked=5, stars={1: 1, 2: 1, 3: 1, 4: 1})
    select = LevelSelectScene(app)
    app.change_scene(select)
    key(select, pygame.K_r)
    assert select.confirm_reset
    select.draw(app.screen)
    key(select, pygame.K_ESCAPE)                  # cancel: nothing lost
    assert app.story.unlocked == 5 and not select.confirm_reset
    key(select, pygame.K_r)
    key(select, pygame.K_RETURN)
    assert app.story == StoryProgress()
    assert StoryProgress.load() == StoryProgress()   # saved to disk as well


def win(scene: WaveFightScene, won: bool) -> None:
    scene.on_finish(WaveResult(won, 0.8 if won else 0.0, 42.0, 2))  # type: ignore[misc]


def test_playing_level_one_unlocks_level_two_and_saves(app: Game) -> None:
    from src.story.story_scenes import LevelResultScene, LevelSelectScene

    app.change_scene(LevelSelectScene(app))
    key(app.scene, pygame.K_RETURN)               # level 1 -> character select
    select = app.scene
    key(select, pygame.K_RETURN)                  # Kage
    for _ in range(60):
        select.update(1 / 60)
    fight = app.scene
    assert isinstance(fight, WaveFightScene)
    assert fight.waves.total_enemies == 2
    win(fight, True)
    result = app.scene
    assert isinstance(result, LevelResultScene) and result.unlocked
    result.draw(app.screen)
    assert app.story.is_unlocked(2)
    assert StoryProgress.load().is_unlocked(2)
    key(result, pygame.K_RETURN)                  # "Nächstes Level" -> select for level 2
    assert "LEVEL 2" in app.scene.heading


def test_losing_offers_retry(app: Game) -> None:
    from src.story.story_scenes import LevelResultScene, play_level

    play_level(app, get_level(1), KAGE)
    win(app.scene, False)
    result = app.scene
    assert isinstance(result, LevelResultScene)
    assert result.menu.options[0].label == "Nochmal versuchen"
    assert not app.story.is_unlocked(2)
    result.draw(app.screen)
    key(result, pygame.K_RETURN)
    assert isinstance(app.scene, WaveFightScene)


# --- stars ------------------------------------------------------------------------------


def result(won: bool = True, hp: float = 0.8, time: float = 10.0) -> WaveResult:
    return WaveResult(won, hp, time, 2)


def test_lost_level_gives_no_stars() -> None:
    assert calculate_stars(get_level(1), result(won=False, hp=0.0)) == 0


def test_one_star_for_clearing_with_little_health() -> None:
    assert calculate_stars(get_level(1), result(hp=0.3)) == 1
    assert calculate_stars(get_level(1), result(hp=0.5)) == 1     # needs MORE than 50 %


def test_two_stars_for_health_but_too_slow() -> None:
    level = get_level(1)
    assert calculate_stars(level, result(hp=0.51, time=time_limit(level) + 1)) == 2


def test_three_stars_for_health_and_speed() -> None:
    level = get_level(1)
    assert calculate_stars(level, result(hp=0.9, time=time_limit(level) - 1)) == 3


def test_speed_alone_is_not_enough_for_three_stars() -> None:
    level = get_level(1)
    assert calculate_stars(level, result(hp=0.2, time=1.0)) == 1


def test_time_limit_grows_with_enemies_and_is_configurable() -> None:
    assert time_limit(get_level(30)) > time_limit(get_level(1))
    assert time_limit(get_level(1)) % 5 == 0
    strict = StarRules(hp_threshold=0.9)
    assert calculate_stars(get_level(1), result(hp=0.8), strict) == 1
    assert STAR_RULES.hp_threshold == 0.5


def test_criteria_texts_for_the_result_screen() -> None:
    lines = criteria(get_level(1), result(hp=0.6, time=999))
    assert [c.achieved for c in lines] == [True, True, False]
    assert "50 %" in lines[1].text


def test_result_screen_stores_best_stars(app: Game) -> None:
    from src.story.story_scenes import LevelResultScene, play_level

    level = get_level(1)
    play_level(app, level, KAGE)
    app.scene.on_finish(result(hp=0.9, time=1.0))
    screen = app.scene
    assert isinstance(screen, LevelResultScene) and screen.stars == 3
    for _ in range(90):
        screen.update(1 / 60)
    screen.draw(app.screen)
    assert app.story.stars_for(1) == 3
    play_level(app, level, KAGE)
    app.scene.on_finish(result(hp=0.2))
    assert app.scene.stars == 1 and app.story.stars_for(1) == 3   # best result kept
