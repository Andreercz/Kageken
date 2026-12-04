"""Tests for the wave manager and the one-against-many fight scene."""

from __future__ import annotations

import random

import pygame
import pytest

from src.game import settings
from src.game.characters import KAGE, RAIKO, YUKI
from src.game.game import Game
from src.game.settings import GameOptions
from src.game.wave_fight import WaveFightScene, WaveResult
from src.game.wave_manager import (
    SPAWN_GAP,
    WAVE_INTRO,
    EnemySpec,
    Side,
    WaveManager,
    WavePhase,
    interleave,
)

DT = 1 / 60
L1 = EnemySpec(RAIKO, Side.LEFT)
L2 = EnemySpec(YUKI, Side.LEFT)
R1 = EnemySpec(YUKI, Side.RIGHT)
BOSS = EnemySpec(KAGE, Side.RIGHT, rank="boss", title="Schattenfürst")


def run(manager: WaveManager, seconds: float, alive: int) -> list[EnemySpec]:
    spawned: list[EnemySpec] = []
    for _ in range(round(seconds / DT)):
        spawned += manager.update(DT, alive)
    return spawned


def test_interleave_alternates_sides_and_puts_bosses_last() -> None:
    assert interleave([BOSS, L1, L2, R1]) == [L1, R1, L2, BOSS]


def test_empty_level_or_wave_is_rejected() -> None:
    with pytest.raises(ValueError):
        WaveManager([])
    with pytest.raises(ValueError):
        WaveManager([[L1], []])


def test_wave_spawns_after_intro_one_by_one() -> None:
    manager = WaveManager([[L1, R1]])
    assert run(manager, WAVE_INTRO - 0.1, alive=0) == []
    assert manager.phase == WavePhase.INTRO
    first = run(manager, 0.2, alive=0)
    assert first == [L1]                          # first enemy enters at once
    second = run(manager, SPAWN_GAP + 0.05, alive=1)
    assert second == [R1]
    assert manager.phase == WavePhase.FIGHTING


def test_next_wave_only_after_all_enemies_are_defeated() -> None:
    manager = WaveManager([[L1], [R1, L2]])
    run(manager, WAVE_INTRO + 0.1, alive=1)       # the spawned enemy is alive
    run(manager, 5.0, alive=1)                    # enemy still alive: wave 1 stays
    assert manager.wave_number == 1 and manager.phase == WavePhase.FIGHTING
    run(manager, DT, alive=0)
    assert manager.wave_number == 2 and manager.phase == WavePhase.INTRO
    spawned = run(manager, WAVE_INTRO + 2 * SPAWN_GAP + 0.1, alive=1)
    assert spawned == [L2, R1]
    run(manager, DT, alive=0)
    assert manager.cleared
    assert manager.total_enemies == 3 and manager.spawned_total == 3


# --- scene -----------------------------------------------------------------------------
@pytest.fixture()
def app(tmp_path, monkeypatch) -> Game:
    monkeypatch.setattr(settings, "OPTIONS_FILE", tmp_path / "options.json")
    game = Game()
    game.options = GameOptions(record_fights=False)
    return game


def step(scene: WaveFightScene, seconds: float) -> None:
    for _ in range(round(seconds / DT)):
        scene.update(DT)


def test_enemies_enter_from_both_sides(app: Game) -> None:
    scene = WaveFightScene(app, KAGE, [[L1, R1]], rng=random.Random(1))
    app.change_scene(scene)
    step(scene, WAVE_INTRO + SPAWN_GAP + 0.1)
    assert len(scene.enemies) == 2
    xs = sorted(e.fighter.x for e in scene.enemies)
    assert xs[0] < scene.player.x < xs[1]
    scene.draw(app.screen)


def test_only_nearest_enemies_may_attack(app: Game) -> None:
    scene = WaveFightScene(app, KAGE, [[L1, L2, R1]], max_attackers=2)
    for spec in (L1, L2, R1):
        scene.spawn(spec)
    scene.enemies[0].fighter.x = scene.player.x - 80
    scene.enemies[1].fighter.x = scene.player.x - 300
    scene.enemies[2].fighter.x = scene.player.x + 90
    assert scene.attackers() == {0, 2}


def test_clearing_all_waves_wins(app: Game) -> None:
    results: list[WaveResult] = []
    scene = WaveFightScene(app, KAGE, [[L1], [R1]], on_finish=results.append)
    app.change_scene(scene)
    for _ in range(2):
        step(scene, WAVE_INTRO + 0.2)
        assert scene.active_enemies
        for enemy in scene.active_enemies:
            enemy.fighter.hp = 0
            enemy.fighter.state = enemy.fighter.state.__class__.KO
        step(scene, 0.1)
    assert scene.result is not None and scene.result.won
    scene.draw(app.screen)
    step(scene, 2.5)
    assert results and results[0].won and results[0].hp_ratio == pytest.approx(1.0)


def test_player_ko_loses_and_boss_bar_draws(app: Game) -> None:
    results: list[WaveResult] = []
    scene = WaveFightScene(app, KAGE, [[BOSS]], on_finish=results.append)
    app.change_scene(scene)
    step(scene, WAVE_INTRO + 0.2)
    assert scene.boss is not None
    scene.draw(app.screen)
    scene.player.hp = 0
    scene.player.state = scene.player.state.__class__.KO
    step(scene, 0.1)
    assert scene.result is not None and not scene.result.won
    step(scene, 2.5)
    assert results and not results[0].won


def test_pause_menu_and_restart(app: Game) -> None:
    scene = WaveFightScene(app, KAGE, [[L1]])
    app.change_scene(scene)
    step(scene, WAVE_INTRO + 0.2)
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0,
                                          unicode=""))
    assert scene.paused
    scene.draw(app.screen)
    scene.restart()
    assert not scene.enemies and scene.waves.wave_number == 1 and not scene.paused


def test_player_heals_between_waves(app: Game) -> None:
    from src.game.wave_fight import WAVE_HEAL

    scene = WaveFightScene(app, KAGE, [[L1], [R1]])
    app.change_scene(scene)
    step(scene, WAVE_INTRO + 0.2)
    scene.player.hp = 30.0
    for enemy in scene.active_enemies:
        enemy.fighter.hp = 0
        enemy.fighter.state = enemy.fighter.state.__class__.KO
    step(scene, 0.1)
    assert scene.waves.wave_number == 2
    assert scene.player.hp == pytest.approx(30 + KAGE.max_hp * WAVE_HEAL)
    assert scene.healed > 0
    scene.draw(app.screen)


def test_enemies_take_turns_attacking(app: Game) -> None:
    from src.controllers.base import FighterInput
    from src.game.wave_fight import ATTACK_GAP

    scene = WaveFightScene(app, KAGE, [[L1, R1]], max_attackers=2)
    for spec in (L1, R1):
        scene.spawn(spec)
    punch = FighterInput(light=True)
    for enemy in scene.enemies:                    # both want to punch every frame
        enemy.controller.get_input = lambda: punch  # type: ignore[method-assign]
        enemy.fighter.x = scene.player.x + (-60 if enemy.spec.side == Side.LEFT else 60)
    scene._step(DT, allow_input=True)
    attacking = [e for e in scene.enemies if e.fighter.is_attacking]
    assert len(attacking) == 1                     # only one may start an attack
    assert scene.attack_gap == pytest.approx(ATTACK_GAP)
