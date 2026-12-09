"""Tests for combos (chain cancels), knockdowns and the new move animations."""

import pytest

from src.controllers.base import NO_INPUT, FighterInput
from src.game.attacks import (
    AIR_KICK,
    CROSS,
    GETUP_FRAMES,
    HEAVY_PUNCH,
    KICK,
    LIGHT_PUNCH,
    SPIN_KICK,
    SWEEP,
    UPPERCUT,
    AttackType,
    combo_follow_up,
)
from src.game.characters import KAGE, ROSTER, TETSU
from src.game.combat import calculate_damage, combo_scale, resolve_combat
from src.game.fighter import BUFFER_FRAMES, Fighter, FighterState
from src.game.graphics.fighter_renderer import FighterRenderer
from src.game.ui import COMBO_SHOW, ComboDisplay

DT = 1 / 60
LIGHT = FighterInput(light=True)
KICK_BUTTON = FighterInput(kick=True)


def make_pair(distance: float = 70) -> tuple[Fighter, Fighter]:
    a = Fighter(KAGE, x=400, facing=1)
    b = Fighter(KAGE, x=400 + distance, facing=-1)
    return a, b


def play(attacker: Fighter, defender: Fighter, presses: dict[int, FighterInput],
         frames: int = 90) -> list[str]:
    """Simulate ``frames`` frames; ``presses`` maps frame -> attacker input.

    Returns the names of all attacks that hit (in order).
    """
    hits = []
    for frame in range(frames):
        attacker.update(presses.get(frame, NO_INPUT), DT)
        defender.update(NO_INPUT, DT)
        hits += [e.attack.name for e in resolve_combat(attacker, defender)]
    return hits


def mash(button: FighterInput, every: int = 4, until: int = 60) -> dict[int, FighterInput]:
    return {frame: button for frame in range(0, until, every)}


# --- routes -----------------------------------------------------------------
def test_combo_routes() -> None:
    special = KAGE.special
    assert combo_follow_up(LIGHT_PUNCH, AttackType.LIGHT, special) is CROSS
    assert combo_follow_up(CROSS, AttackType.LIGHT, special) is UPPERCUT
    assert combo_follow_up(CROSS, AttackType.KICK, special) is SPIN_KICK
    assert combo_follow_up(KICK, AttackType.KICK, special) is SPIN_KICK
    assert combo_follow_up(LIGHT_PUNCH, AttackType.HEAVY, special) is HEAVY_PUNCH
    assert combo_follow_up(KICK, AttackType.SPECIAL, special) is special
    assert combo_follow_up(UPPERCUT, AttackType.LIGHT, special) is None  # finisher
    assert combo_follow_up(special, AttackType.LIGHT, special) is None


# --- chaining ---------------------------------------------------------------
def test_three_hit_combo_knocks_down() -> None:
    a, b = make_pair()
    hits = play(a, b, mash(LIGHT))
    assert hits[:3] == [LIGHT_PUNCH.name, CROSS.name, UPPERCUT.name]
    assert b.knocked_down or b.state == FighterState.IDLE
    assert b.last_hit_by == UPPERCUT.name


def test_combo_counter_counts_clean_hits() -> None:
    a, b = make_pair()
    play(a, b, mash(LIGHT), frames=30)
    assert b.combo_hits == 3
    assert b.knocked_down


def test_kick_kick_chains_into_spin_kick() -> None:
    a, b = make_pair(90)
    hits = play(a, b, mash(KICK_BUTTON))
    assert hits[:2] == [KICK.name, SPIN_KICK.name]


def test_whiffed_attack_does_not_chain() -> None:
    a, _ = make_pair()
    far = Fighter(KAGE, x=900, facing=-1)
    a.update(LIGHT, DT)
    for _ in range(LIGHT_PUNCH.total_frames - 2):
        a.update(LIGHT, DT)
        resolve_combat(a, far)
        assert a.attack is LIGHT_PUNCH          # no cancel without contact


def test_early_press_is_buffered_until_the_cancel_window() -> None:
    a, b = make_pair()
    a.update(LIGHT, DT)
    a.update(LIGHT, DT)                          # pressed during the jab's startup
    play(a, b, {}, frames=LIGHT_PUNCH.startup + LIGHT_PUNCH.active)
    assert a.attack is CROSS


def test_buffered_button_expires() -> None:
    f = Fighter(KAGE, x=300)
    f.update(FighterInput(heavy=True), DT)
    f.update(LIGHT, DT)
    assert f.buffered == AttackType.LIGHT
    for _ in range(BUFFER_FRAMES + 1):
        f.update(NO_INPUT, DT)
    assert f.buffered is None and f.attack is HEAVY_PUNCH


def test_blocked_attacks_also_chain() -> None:
    a, b = make_pair()
    back = FighterInput(right=True)              # b holds away from a -> blocks
    a.update(LIGHT, DT)
    chained = False
    for frame in range(20):
        b.update(back, DT)
        resolve_combat(a, b)
        a.update(LIGHT if frame % 3 == 0 else NO_INPUT, DT)
        chained = chained or a.attack is CROSS
    assert b.state == FighterState.BLOCKSTUN or chained
    assert chained
    assert b.combo_hits == 0                     # blocked hits are no combo


def test_special_cancel_needs_a_ready_special() -> None:
    a, b = make_pair()
    a.special_cooldown = 3.0
    play(a, b, {0: LIGHT, 5: FighterInput(special=True)}, frames=20)
    assert a.attack is not KAGE.special


def _max_jab_distance(attacker: Fighter, defender: Fighter) -> float:
    """Largest centre distance at which a jab still connects."""
    distance = 40.0
    while True:
        a = Fighter(attacker.stats, x=300, facing=1)
        b = Fighter(defender.stats, x=300 + distance + 2, facing=-1)
        if not play(a, b, {0: LIGHT}, frames=LIGHT_PUNCH.total_frames):
            return distance
        distance += 2


@pytest.mark.parametrize("stats", ROSTER, ids=lambda s: s.name)
def test_combos_connect_at_max_range_for_every_fighter(stats) -> None:  # noqa: ANN001
    """Pushback from earlier hits must never let a follow-up whiff."""
    for target in (KAGE, TETSU):
        distance = _max_jab_distance(Fighter(stats, x=0), Fighter(target, x=0))
        for presses, names in ((LIGHT, [LIGHT_PUNCH.name, CROSS.name, UPPERCUT.name]),
                               (KICK_BUTTON, [KICK.name, SPIN_KICK.name])):
            a = Fighter(stats, x=300, facing=1)
            b = Fighter(target, x=300 + distance, facing=-1)
            hits = play(a, b, mash(presses))
            assert hits[:len(names)] == names, (stats.name, target.name, hits)


# --- damage scaling ---------------------------------------------------------
def test_combo_scaling() -> None:
    assert combo_scale(0) == combo_scale(1) == 1.0
    assert combo_scale(2) == pytest.approx(0.9)
    assert combo_scale(30) == 0.5
    assert calculate_damage(UPPERCUT, 1.0, blocked=False, combo_hits=2) == pytest.approx(
        UPPERCUT.damage * 0.9)


def test_combo_deals_scaled_damage() -> None:
    a, b = make_pair()
    play(a, b, mash(LIGHT), frames=30)
    expected = LIGHT_PUNCH.damage + CROSS.damage + UPPERCUT.damage * 0.9
    assert b.max_hp - b.hp == pytest.approx(expected * KAGE.damage_mult)


# --- knockdown --------------------------------------------------------------
def test_knocked_down_fighter_is_invulnerable_and_gets_up() -> None:
    a, b = make_pair()
    b.take_hit(5, stun=40, knockback_dir=1, knockback=100, blocked=False, knockdown=True)
    assert b.knocked_down and b.invulnerable and not b.on_ground
    a.update(LIGHT, DT)
    for _ in range(LIGHT_PUNCH.total_frames):
        b.update(NO_INPUT, DT)
        assert not resolve_combat(a, b)
        a.update(NO_INPUT, DT)
    seen_getup = False
    for _ in range(200):
        b.update(NO_INPUT, DT)
        seen_getup = seen_getup or b.getting_up
        if b.state == FighterState.IDLE:
            break
    assert seen_getup
    assert b.state == FighterState.IDLE
    assert not b.knocked_down and b.combo_hits == 0


def test_blocked_knockdown_does_not_knock_down() -> None:
    _, b = make_pair()
    b.take_hit(1, stun=10, knockback_dir=1, knockback=100, blocked=True, knockdown=True)
    assert not b.knocked_down and b.on_ground


def test_floor_time_starts_on_landing() -> None:
    _, b = make_pair()
    b.take_hit(1, stun=GETUP_FRAMES + 5, knockback_dir=1, knockback=0, blocked=False,
               knockdown=True)
    while not b.on_ground:
        b.update(NO_INPUT, DT)
        assert b.stun_frames == GETUP_FRAMES + 5


# --- move variants ----------------------------------------------------------
def test_crouching_kick_is_a_sweep() -> None:
    f = Fighter(KAGE, x=300)
    f.update(FighterInput(crouch=True, kick=True), DT)
    assert f.attack is SWEEP and f.crouching


def test_jumping_kick_is_a_flying_kick() -> None:
    f = Fighter(KAGE, x=300)
    f.update(FighterInput(jump=True), DT)
    f.update(KICK_BUTTON, DT)
    assert f.attack is AIR_KICK


def test_sweep_knocks_down() -> None:
    a, b = make_pair(90)
    hits = play(a, b, {0: FighterInput(crouch=True, kick=True)}, frames=30)
    assert hits == [SWEEP.name]
    assert b.knocked_down
    assert not b.last_hit_high


# --- HUD --------------------------------------------------------------------
def test_combo_display_shows_and_fades() -> None:
    display = ComboDisplay("left")
    display.update(DT, 1)
    assert not display.visible                   # a single hit is no combo
    display.update(DT, 2)
    display.update(DT, 3, "Aufwärtshaken")
    assert display.visible and display.hits == 3 and display.finisher == "Aufwärtshaken"
    for _ in range(int(COMBO_SHOW * 60) + 2):
        display.update(DT, 0)
    assert not display.visible


# --- animation --------------------------------------------------------------
@pytest.mark.parametrize("attack", [CROSS, UPPERCUT, SPIN_KICK, SWEEP, AIR_KICK])
def test_new_moves_render(attack) -> None:  # noqa: ANN001
    for stats in ROSTER:
        f = Fighter(stats, x=300)
        renderer = FighterRenderer(stats)
        f.attack, f.state = attack, FighterState.ATTACK
        for frame in range(attack.total_frames):
            f.attack_frame = frame
            renderer.render(f)


def test_knockdown_and_victory_render() -> None:
    a, b = make_pair()
    renderer = FighterRenderer(KAGE)
    b.take_hit(1, stun=40, knockback_dir=1, knockback=100, blocked=False, knockdown=True)
    for _ in range(120):
        b.update(NO_INPUT, DT)
        renderer.render(b)
    assert renderer.ko_angle == 0.0              # back on its feet
    a.victorious = True
    image, _, _ = FighterRenderer(KAGE).render(a)
    assert image.get_width() > 0
