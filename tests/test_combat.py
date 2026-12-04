"""Tests for damage calculation, hit detection and blocking."""

import pytest

from src.controllers.base import NO_INPUT, FighterInput
from src.game.attacks import DEFAULT_SPECIAL, HEAVY_PUNCH, LIGHT_PUNCH
from src.game.characters import KAGE, RAIKO
from src.game.combat import (
    BLOCK_DAMAGE_FACTOR,
    calculate_damage,
    resolve_combat,
    separate_fighters,
)
from src.game.fighter import Fighter, FighterState

DT = 1 / 60


def make_pair(distance: float = 70) -> tuple[Fighter, Fighter]:
    """Two fighters facing each other at ``distance`` px (centre to centre)."""
    a = Fighter(KAGE, x=400, facing=1)
    b = Fighter(KAGE, x=400 + distance, facing=-1)
    return a, b


def run_attack(attacker: Fighter, defender: Fighter, button: FighterInput,
               defender_input: FighterInput = NO_INPUT, frames: int = 40) -> list:
    """Press ``button`` once and simulate until the attack is over."""
    events = []
    attacker.update(button, DT)
    for _ in range(frames):
        defender.update(defender_input, DT)
        events += resolve_combat(attacker, defender)
        attacker.update(NO_INPUT, DT)
    return events


# --- damage -----------------------------------------------------------------
def test_damage_uses_character_multiplier() -> None:
    assert calculate_damage(HEAVY_PUNCH, 1.0, blocked=False) == HEAVY_PUNCH.damage
    assert calculate_damage(HEAVY_PUNCH, 1.5, blocked=False) == pytest.approx(
        HEAVY_PUNCH.damage * 1.5
    )


def test_block_reduces_damage() -> None:
    full = calculate_damage(HEAVY_PUNCH, 1.0, blocked=False)
    blocked = calculate_damage(HEAVY_PUNCH, 1.0, blocked=True)
    assert blocked < full
    assert blocked == pytest.approx(full * BLOCK_DAMAGE_FACTOR)


# --- hits -------------------------------------------------------------------
def test_light_punch_hits_in_range_and_reduces_hp() -> None:
    a, b = make_pair(70)
    events = run_attack(a, b, FighterInput(light=True))
    assert len(events) == 1
    assert b.hp == pytest.approx(KAGE.max_hp - LIGHT_PUNCH.damage)


def test_attack_hits_only_once() -> None:
    a, b = make_pair(70)
    events = run_attack(a, b, FighterInput(heavy=True))
    assert len(events) == 1


def test_attack_misses_out_of_range() -> None:
    a, b = make_pair(400)
    events = run_attack(a, b, FighterInput(light=True))
    assert events == []
    assert b.hp == KAGE.max_hp


def test_hit_puts_defender_in_hitstun() -> None:
    a, b = make_pair(70)
    a.update(FighterInput(light=True), DT)
    for _ in range(LIGHT_PUNCH.startup + 1):
        a.update(NO_INPUT, DT)
        if resolve_combat(a, b):
            break
    assert b.state == FighterState.HITSTUN


def test_holding_back_blocks() -> None:
    a, b = make_pair(70)
    # b stands right of a, so "back" for b is right.
    events = run_attack(a, b, FighterInput(heavy=True),
                        defender_input=FighterInput(right=True))
    assert len(events) == 1
    assert events[0].blocked
    expected = KAGE.max_hp - HEAVY_PUNCH.damage * BLOCK_DAMAGE_FACTOR
    assert b.hp == pytest.approx(expected)


def test_holding_forward_does_not_block() -> None:
    a, b = make_pair(70)
    events = run_attack(a, b, FighterInput(light=True),
                        defender_input=FighterInput(left=True))
    assert events and not events[0].blocked


def test_ko_when_hp_reaches_zero() -> None:
    a, b = make_pair(70)
    b.hp = 1
    run_attack(a, b, FighterInput(light=True))
    assert b.hp == 0
    assert b.is_ko


# --- special ----------------------------------------------------------------
def test_special_has_cooldown() -> None:
    f = Fighter(KAGE, x=300)
    f.update(FighterInput(special=True), DT)
    assert f.attack is DEFAULT_SPECIAL
    assert not f.special_ready
    for _ in range(DEFAULT_SPECIAL.total_frames + 2):
        f.update(NO_INPUT, DT)
    f.update(FighterInput(special=True), DT)
    assert f.attack is None  # still on cooldown
    for _ in range(int(DEFAULT_SPECIAL.cooldown * 60) + 2):
        f.update(NO_INPUT, DT)
    assert f.special_ready


# --- collision --------------------------------------------------------------
def test_fighters_cannot_overlap() -> None:
    a = Fighter(KAGE, x=400, facing=1)
    b = Fighter(RAIKO, x=420, facing=-1)
    separate_fighters(a, b)
    assert not a.rect.colliderect(b.rect)
