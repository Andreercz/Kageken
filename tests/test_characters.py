"""Tests for the roster and the different special attack mechanics."""

import pytest

from src.controllers.base import NO_INPUT, FighterInput
from src.game import settings
from src.game.characters import HANA, KAGE, ROSTER, TETSU, YUKI, get_character
from src.game.combat import resolve_combat
from src.game.fighter import Fighter
from src.game.projectile import Projectile
from src.game.settings import GameOptions

DT = 1 / 60


def test_roster_has_at_least_six_unique_characters() -> None:
    assert len(ROSTER) >= 6
    assert len({c.name for c in ROSTER}) == len(ROSTER)
    assert len({c.special.name for c in ROSTER}) == len(ROSTER)


@pytest.mark.parametrize("field", ["max_hp", "damage_mult", "walk_speed",
                                   "jump_power"])
def test_characters_differ_in_every_stat(field: str) -> None:
    values = {getattr(c, field) for c in ROSTER}
    assert len(values) > 1


def test_every_special_has_cooldown_and_description() -> None:
    for character in ROSTER:
        assert character.special.cooldown > 0
        assert character.special.description


def test_get_character_is_case_insensitive() -> None:
    assert get_character("yuki") is YUKI
    with pytest.raises(KeyError):
        get_character("nobody")


def _fire_special(attacker: Fighter, defender: Fighter,
                  frames: int = 120) -> tuple[list, list[Projectile]]:
    """Press special once and simulate, collecting hits and projectiles."""
    projectiles: list[Projectile] = []
    events = []
    attacker.update(FighterInput(special=True), DT)
    for _ in range(frames):
        attacker.update(NO_INPUT, DT)
        defender.update(NO_INPUT, DT)
        projectiles += attacker.pop_projectiles()
        for p in projectiles:
            p.update(DT)
        events += resolve_combat(attacker, defender, projectiles)
        projectiles = [p for p in projectiles if p.alive]
    return events, projectiles


def test_projectile_special_hits_from_far_away() -> None:
    yuki = Fighter(YUKI, x=150, facing=1)
    target = Fighter(KAGE, x=700, facing=-1)
    events, remaining = _fire_special(yuki, target)
    assert len(events) == 1
    assert events[0].projectile is not None
    assert target.hp < KAGE.max_hp
    assert remaining == []  # the projectile is consumed on hit


def test_projectile_disappears_after_lifetime() -> None:
    yuki = Fighter(YUKI, x=150, facing=1)
    yuki.update(FighterInput(special=True), DT)
    spawned: list[Projectile] = []
    for _ in range(YUKI.special.startup + 1):
        yuki.update(NO_INPUT, DT)
        spawned += yuki.pop_projectiles()
    assert len(spawned) == 1
    proj = spawned[0]
    for _ in range(int(YUKI.special.projectile.lifetime * 60) + 5):
        proj.update(DT)
    assert not proj.alive


def test_ground_wave_hits_crouching_opponent() -> None:
    tetsu = Fighter(TETSU, x=150, facing=1)
    target = Fighter(KAGE, x=600, facing=-1)
    target.update(FighterInput(crouch=True), DT)
    projectiles: list[Projectile] = []
    events = []
    tetsu.update(FighterInput(special=True), DT)
    for _ in range(150):
        tetsu.update(NO_INPUT, DT)
        target.update(FighterInput(crouch=True), DT)
        projectiles += tetsu.pop_projectiles()
        for p in projectiles:
            p.update(DT)
        events += resolve_combat(tetsu, target, projectiles)
        projectiles = [p for p in projectiles if p.alive]
    assert events, "low wave should hit a crouching fighter"


def test_rising_special_lifts_attacker() -> None:
    hana = Fighter(HANA, x=300)
    hana.update(FighterInput(special=True), DT)
    for _ in range(HANA.special.startup + 2):
        hana.update(NO_INPUT, DT)
    assert not hana.on_ground
    assert hana.y < settings.GROUND_Y


def test_opposing_projectiles_cancel_each_other() -> None:
    a = Fighter(YUKI, x=200, facing=1)
    b = Fighter(YUKI, x=760, facing=-1)
    pa = Projectile(a, YUKI.special, 470, 400, 1)
    pb = Projectile(b, YUKI.special, 480, 400, -1)
    resolve_combat(a, b, [pa, pb])
    assert not pa.alive and not pb.alive


def test_options_roundtrip(tmp_path) -> None:
    path = tmp_path / "options.json"
    GameOptions(record_fights=False).save(path)
    assert GameOptions.load(path).record_fights is False


def test_options_fall_back_to_defaults(tmp_path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("not json")
    assert GameOptions.load(path) == GameOptions()


# --- the four newer characters and the anime renderer --------------------------------
def test_roster_has_ten_distinct_characters() -> None:
    from src.game.characters import KURO, MEI, REN, SORA

    assert len(ROSTER) == 10
    for character in (REN, SORA, KURO, MEI):
        assert character in ROSTER
        assert character.special.description


def test_every_character_has_its_own_look_and_special_pose() -> None:
    from src.game.graphics.fighter_renderer import SPECIAL_POSES
    from src.game.graphics.heads import Head
    from src.game.graphics.looks import LOOKS

    styles = {LOOKS[c.name].head_style for c in ROSTER}
    assert len(styles) == len(ROSTER)                     # every hairstyle is unique
    for character in ROSTER:
        look = LOOKS[character.name]
        assert hasattr(Head, look.head_style)
        assert look.special_fx in SPECIAL_POSES


def test_projectile_specials_draw_in_both_directions() -> None:
    import pygame

    from src.game.characters import MEI, REN
    from src.game.fighter import Fighter
    from src.game.projectile import Projectile

    screen = pygame.Surface((320, 200))
    for stats in (REN, MEI):
        for direction in (1, -1):
            for age in (0.0, 0.05, 0.2, 0.4):     # includes the edge-on talisman
                projectile = Projectile(Fighter(stats, x=0), stats.special, 160, 100, direction)
                projectile.age = age
                projectile.draw(screen)


def test_painter_shapes_stay_inside_their_outline() -> None:
    import pygame

    from src.game.graphics.painter import Painter

    canvas = pygame.Surface((100, 100), pygame.SRCALPHA)
    paint = Painter(canvas, (50, 50), 1.0, (0, 0, 0))
    paint.limb((-20, 0), (20, 0), 16, 8, (200, 100, 50))
    assert canvas.get_at((50, 50))[3] == 255          # filled
    assert canvas.get_at((50, 50))[:3] != (0, 0, 0)   # not outline colour inside
    assert canvas.get_at((50, 20))[3] == 0            # nothing far away
