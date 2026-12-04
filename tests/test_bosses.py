"""Tests for mini-bosses, bosses and their attack patterns."""

from __future__ import annotations

import pytest

from src.game.characters import KAGE, ROSTER
from src.game.game import Game
from src.game.graphics.looks import LOOKS, look_for
from src.game.settings import GameOptions
from src.game.wave_fight import WaveFightScene
from src.game.wave_manager import WAVE_INTRO
from src.story.bosses import (
    BOSS,
    BOSSES,
    MINIBOSS,
    BossBrain,
    boss_spec,
    boss_stats,
    get_boss,
)
from src.story.levels import BOSS_LEVELS, LEVELS, build_waves, get_level

NORMAL_HP = max(c.max_hp for c in ROSTER)


def test_boss_schedule() -> None:
    minis = [n for n, ids in BOSS_LEVELS.items() if get_boss(ids[0]).rank == MINIBOSS]
    bosses = [n for n, ids in BOSS_LEVELS.items() if get_boss(ids[0]).rank == BOSS]
    assert sorted(minis) == [5, 10, 20, 25]
    assert sorted(bosses) == [15, 30]
    assert all(not lv.bosses for lv in LEVELS if lv.number % 5)


def test_minibosses_are_bigger_and_stronger_with_own_special() -> None:
    specials = {c.special.name for c in ROSTER}
    for boss in BOSSES.values():
        stats = boss_stats(boss)
        assert stats.height > boss.base.height and stats.width > boss.base.width
        assert stats.max_hp > NORMAL_HP
        # stronger than every regular enemy of the story (scaled roster fighters)
        assert boss.damage > max(lv.dmg for lv in LEVELS)
        assert boss.max_hp > max(lv.hp for lv in LEVELS) * NORMAL_HP
        assert all(p.attack.name not in specials for p in boss.patterns)


def test_main_bosses_are_much_stronger_with_several_patterns() -> None:
    minis = [b for b in BOSSES.values() if b.rank == MINIBOSS]
    for boss in (b for b in BOSSES.values() if b.rank == BOSS):
        assert len(boss.patterns) >= 3
        assert boss.max_hp > max(m.max_hp for m in minis)
        assert boss.size > max(m.size for m in minis)
        assert 0 < boss.enrage_at < 1


def test_every_boss_variant_has_its_own_look() -> None:
    for boss in BOSSES.values():
        for i, pattern in enumerate(boss.patterns):
            stats = boss_stats(boss, i)
            assert stats.name in LOOKS
            assert look_for(stats).special_fx == pattern.fx
            assert stats.special is pattern.attack


def test_unknown_boss_is_an_error() -> None:
    with pytest.raises(ValueError):
        get_boss("nobody")


def test_bosses_get_their_own_final_wave() -> None:
    level = get_level(15)
    waves = build_waves(level)
    assert [e.title for e in waves[-1]] == ["Der Eiserne Shogun"]
    assert not any(e.is_boss for wave in waves[:-1] for e in wave)
    assert level.enemy_count == sum(len(w) for w in waves)
    assert level.wave_count == len(waves)


def test_brain_cycles_patterns_after_the_special_ends() -> None:
    shogun = get_boss("shogun")
    brain = BossBrain(shogun)
    assert brain.update(0.0, 1.0) == (None, "")
    stats, event = brain.update(3.5, 1.0, busy=True)     # special just used, still busy
    assert stats is None and event == ""
    stats, event = brain.update(3.4, 1.0, busy=False)
    assert event == "pattern" and stats is not None
    assert stats.special is shogun.patterns[1].attack


def test_brain_enters_phase_two_once() -> None:
    shogun = get_boss("shogun")
    brain = BossBrain(shogun)
    stats, event = brain.update(0.0, 0.45)
    assert event == "enrage" and stats is not None
    assert stats.walk_speed > boss_stats(shogun).walk_speed
    assert stats.special.cooldown < shogun.patterns[0].attack.cooldown
    assert brain.update(0.0, 0.3) == (None, "")


@pytest.fixture()
def app() -> Game:
    game = Game()
    game.options = GameOptions(record_fights=False)
    return game


def test_boss_fight_uses_brain_and_always_attacks(app: Game) -> None:
    scene = WaveFightScene(app, KAGE, [[boss_spec(get_boss("kagemaru"))]])
    app.change_scene(scene)
    for _ in range(round((WAVE_INTRO + 0.3) * 60)):
        scene.update(1 / 60)
    boss = scene.boss
    assert boss is not None and boss.brain is not None
    boss.fighter.x = scene.player.x + 600
    assert scene.attackers() == {scene.enemies.index(boss)}
    boss.fighter.hp = boss.fighter.stats.max_hp * 0.4
    scene.update(1 / 60)
    assert boss.enraged and scene.banner is not None
    scene.draw(app.screen)
