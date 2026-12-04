"""Tests for resolution-independent drawing (Retina support)."""

from __future__ import annotations

from collections.abc import Iterator

import pygame
import pytest

from src.controllers.base import NO_INPUT, FighterInput
from src.game import gfx
from src.game.characters import ROSTER
from src.game.display import PygameDisplay, create_display
from src.game.fighter import Fighter
from src.game.graphics.fighter_renderer import FighterRenderer, render_portrait
from src.game.graphics.stage import Stage


@pytest.fixture
def scale2() -> Iterator[None]:
    """Draw at Retina scale during the test, restore afterwards."""
    with gfx.render_scale(2):
        yield


def test_scale_one_is_identity() -> None:
    assert gfx.SCALE == 1
    assert gfx.rect_px(pygame.Rect(10, 20, 30, 40)) == pygame.Rect(10, 20, 30, 40)
    assert gfx.pt((3.5, 4)) == (3.5, 4)


def test_conversions_at_scale_two(scale2: None) -> None:
    assert gfx.px(12) == 24
    assert gfx.rect_px((10, 20, 30, 40)) == pygame.Rect(20, 40, 60, 80)
    assert gfx.width_px(0) == 0          # 0 still means "filled"
    assert gfx.width_px(0.2) == 1        # thin lines never vanish
    assert gfx.surface((100, 50)).get_size() == (200, 100)
    assert gfx.logical_size(pygame.Surface((1920, 1080))) == (960, 540)


def test_render_scale_restores_previous_scale() -> None:
    with gfx.render_scale(3):
        assert gfx.SCALE == 3
    assert gfx.SCALE == 1


def test_text_reports_logical_size(scale2: None) -> None:
    font = gfx.Font.default(30)
    text = font.render("Kageken", True, (255, 255, 255))
    assert text.image.get_width() == pytest.approx(text.get_width() * 2, abs=2)
    rect = text.get_rect(center=(480, 270))
    assert rect.center == (480, 270)


def test_blit_scales_position(scale2: None) -> None:
    target = gfx.surface((100, 100))
    target.fill((0, 0, 0))
    dot = pygame.Surface((2, 2))
    dot.fill((255, 0, 0))
    gfx.blit(target, dot, (10, 20))
    assert target.get_at((20, 40))[:3] == (255, 0, 0)
    assert target.get_at((10, 20))[:3] == (0, 0, 0)


def test_shapes_land_on_scaled_pixels(scale2: None) -> None:
    target = gfx.surface((100, 100))
    target.fill((0, 0, 0))
    gfx.rect(target, (0, 255, 0), (10, 10, 5, 5))
    assert target.get_at((25, 25))[:3] == (0, 255, 0)   # logical (12.5, 12.5)
    assert target.get_at((31, 31))[:3] == (0, 0, 0)     # outside the 10..15 box


def test_fighters_and_stage_draw_at_scale_two(scale2: None) -> None:
    screen = gfx.surface((960, 540))
    stage = Stage()
    stage.update(1 / 60)
    stage.draw(screen)
    for stats in ROSTER:
        fighter = Fighter(stats, x=480)
        fighter.update(FighterInput(special=True), 1 / 60)
        for _ in range(20):
            fighter.update(NO_INPUT, 1 / 60)
            fighter.draw(screen, show_boxes=True)


def test_renderer_output_matches_scale(scale2: None) -> None:
    fighter = Fighter(ROSTER[0], x=480)
    renderer = FighterRenderer(ROSTER[0])
    image, _, _ = renderer.render(fighter, crop=False)
    assert image.get_size() == (renderer.cw * 2, renderer.ch * 2)


def test_portrait_has_pixel_size(scale2: None) -> None:
    portrait = render_portrait(ROSTER[1], (100, 70), lambda s: Fighter(s, x=0))
    assert portrait.get_size() == (200, 140)


def test_headless_uses_classic_window() -> None:
    display = create_display("test", (320, 180))
    assert isinstance(display, PygameDisplay)
    assert display.scale == 1
    display.close()


# --- window layout, fullscreen option, layout helpers ----------------------------------
def test_fit_keeps_16_to_9_and_centres() -> None:
    from src.game.display import fit

    scale, size, offset = fit((960, 540), (2940, 1846))      # 16:10 MacBook fullscreen
    assert size == (2940, 1654)
    assert offset == (0, 96)
    assert scale == pytest.approx(2940 / 960)
    scale, size, offset = fit((960, 540), (1920, 1080))
    assert (scale, size, offset) == (2.0, (1920, 1080), (0, 0))


def test_fullscreen_option_round_trip(tmp_path) -> None:
    from src.game.settings import GameOptions

    path = tmp_path / "options.json"
    GameOptions(fullscreen=False).save(path)
    assert GameOptions.load(path).fullscreen is False
    assert GameOptions.load(tmp_path / "missing.json").fullscreen is True


def test_headless_display_ignores_fullscreen() -> None:
    display = create_display("test", (320, 180), fullscreen=True)
    assert display.fullscreen is False
    display.set_fullscreen(True)
    assert not display.poll_resize()
    display.close()


def test_wrap_text_respects_width() -> None:
    from src.game.ui import Fonts, wrap_text

    fonts = Fonts()
    lines = wrap_text("Langsame Bodenwelle - Ducken hilft nicht", fonts.tiny, 120)
    assert len(lines) >= 2
    assert all(fonts.tiny.size(line)[0] <= 120 for line in lines)
    assert " ".join(lines) == "Langsame Bodenwelle - Ducken hilft nicht"


def test_font_render_is_cached() -> None:
    font = gfx.Font.default(20)
    assert font.render("Kageken", True, (255, 255, 255)) is font.render("Kageken", True,
                                                                        (255, 255, 255))


def test_showcase_animates_and_switches(scale2: None) -> None:
    from src.game.graphics.showcase import Showcase

    screen = gfx.surface((960, 540))
    show = Showcase(ROSTER[0], x=480, facing=1, zoom=2.0)
    for _ in range(5):
        show.update(1 / 60)
        show.draw(screen)
    show.set_character(ROSTER[3])
    assert show.stats is ROSTER[3]
    show.draw(screen, silhouette=True)


# --- arenas, saved bindings, animation ----------------------------------------------------
def test_ten_arenas_build_and_animate() -> None:
    from src.game.graphics.arenas import ARENAS, preview

    assert len(ARENAS) == 10
    assert len({a.name for a in ARENAS}) == 10
    screen = gfx.surface((960, 540))
    for arena in ARENAS:
        stage = Stage(arena)
        for _ in range(30):
            stage.update(1 / 30)
        stage.draw(screen, dim=60)
        assert preview(arena, (84, 48)).get_size() == (84, 48)


def test_key_bindings_survive_save_and_load(tmp_path) -> None:
    from src.controllers.keyboard_controller import (
        PLAYER2_KEYS,
        KeyBindings,
        bindings_from_options,
    )
    from src.game.settings import GameOptions

    path = tmp_path / "options.json"
    options = GameOptions(key_bindings=[{"jump": pygame.K_SPACE}, {"left": "kaputt"}])
    options.save(path)
    p1, p2 = bindings_from_options(GameOptions.load(path).key_bindings)
    assert p1.jump == pygame.K_SPACE and p1.left == pygame.K_a
    assert p2 == PLAYER2_KEYS                               # broken entry -> default
    assert KeyBindings.from_dict(p1.to_dict(), PLAYER2_KEYS) == p1


def test_fast_jump_becomes_somersault() -> None:
    fighter = Fighter(ROSTER[0], x=480)
    renderer = FighterRenderer(ROSTER[0])
    renderer.render(fighter)
    fighter.update(FighterInput(jump=True, right=True), 1 / 60)
    for _ in range(12):
        fighter.update(FighterInput(right=True), 1 / 60)
    assert renderer._flipping(fighter)
    _, joints, _ = renderer.render(fighter)
    assert joints.head[1] > joints.hip[1] - 5      # upside down (or close to it) mid-air


def test_landing_squashes_and_raises_dust() -> None:
    fighter = Fighter(ROSTER[1], x=480)
    renderer = FighterRenderer(ROSTER[1])
    screen = gfx.surface((960, 540))
    fighter.update(FighterInput(jump=True), 1 / 60)
    for _ in range(120):
        fighter.update(NO_INPUT, 1 / 60)
        renderer.draw(fighter, screen)
        if fighter.on_ground:
            break
    renderer.draw(fighter, screen)
    assert renderer.dust                         # landing puff
    assert fighter.on_ground
