"""Tests for basic fighter movement and physics."""

from src.controllers.base import NO_INPUT, FighterInput
from src.game import settings
from src.game.characters import KAGE
from src.game.fighter import Fighter

DT = 1 / 60


def test_walks_right() -> None:
    f = Fighter(KAGE, x=300, facing=1)
    f.update(FighterInput(right=True), DT)
    assert f.x > 300


def test_walking_backwards_is_slower() -> None:
    fwd = Fighter(KAGE, x=300, facing=1)
    back = Fighter(KAGE, x=300, facing=1)
    fwd.update(FighterInput(right=True), DT)
    back.update(FighterInput(left=True), DT)
    assert abs(back.x - 300) < abs(fwd.x - 300)


def test_faces_towards_opponent() -> None:
    f = Fighter(KAGE, x=300, facing=1)
    f.face_towards(100)
    assert f.facing == -1


def test_jump_leaves_ground_and_lands_again() -> None:
    f = Fighter(KAGE, x=300)
    f.update(FighterInput(jump=True), DT)
    assert not f.on_ground
    assert f.y < settings.GROUND_Y
    for _ in range(300):
        f.update(NO_INPUT, DT)
    assert f.on_ground
    assert f.y == settings.GROUND_Y


def test_crouch_reduces_height_and_blocks_walking() -> None:
    f = Fighter(KAGE, x=300)
    f.update(FighterInput(crouch=True, right=True), DT)
    assert f.crouching
    assert f.height < KAGE.height
    assert f.x == 300


def test_fighter_stays_on_screen() -> None:
    f = Fighter(KAGE, x=100)
    for _ in range(200):
        f.update(FighterInput(left=True), DT)
    assert f.rect.left >= settings.STAGE_MARGIN - 1
