"""Tests for menus, scene flow, pause, keyboard input and UI helpers."""

import pygame
import pytest

from src.controllers.ai_controller import AIController, RuleBasedPolicy
from src.controllers.base import NO_INPUT, Controller, FighterInput
from src.controllers.keyboard_controller import PLAYER1_KEYS, PLAYER2_KEYS, KeyboardController
from src.game import settings
from src.game.character_select import CharacterSelectScene
from src.game.characters import KAGE, RAIKO
from src.game.fight_scene import FightScene
from src.game.fighter import Fighter
from src.game.game import Game
from src.game.menu import DifficultyScene, MainMenuScene, MenuOption, OptionList
from src.game.result_scene import ResultScene
from src.game.rounds import RoundPhase
from src.game.settings import AIMode, GameMode, GameOptions
from src.game.ui import HealthBar


@pytest.fixture()
def app(tmp_path, monkeypatch) -> Game:
    """A headless game whose options live in a temporary file."""
    monkeypatch.setattr(settings, "OPTIONS_FILE", tmp_path / "options.json")
    game = Game()
    game.options = GameOptions(record_fights=False)
    return game


def key(scene, code: int) -> None:
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code))


class FakeKeys:
    """Stand-in for pygame.key.get_pressed()."""

    def __init__(self) -> None:
        self.down: set[int] = set()

    def __getitem__(self, code: int) -> bool:
        return code in self.down


class Scripted(Controller):
    def __init__(self, inputs: dict[int, FighterInput]) -> None:
        self.inputs = inputs
        self.frame = 0

    def get_input(self) -> FighterInput:
        self.frame += 1
        return self.inputs.get(self.frame, NO_INPUT)


# --- keyboard controller ------------------------------------------------------------
def test_keyboard_attack_fires_once_per_press() -> None:
    keys = FakeKeys()
    controller = KeyboardController(PLAYER1_KEYS, key_source=lambda: keys)
    keys.down = {pygame.K_f, pygame.K_d}
    first = controller.get_input()
    held = controller.get_input()
    assert first.light and first.right
    assert not held.light and held.right      # held key does not repeat
    keys.down = set()
    controller.get_input()
    keys.down = {pygame.K_f}
    assert controller.get_input().light        # pressed again -> fires again


# --- widgets ------------------------------------------------------------------------
def test_option_list_wraps_and_confirms() -> None:
    chosen: list[str] = []
    menu = OptionList([MenuOption("a", lambda: chosen.append("a")),
                       MenuOption("b", lambda: chosen.append("b"))])
    key(menu, pygame.K_UP)
    assert menu.selected == 1
    key(menu, pygame.K_DOWN)
    assert menu.selected == 0
    key(menu, pygame.K_RETURN)
    assert chosen == ["a"]


def test_health_bar_trail_follows_hp() -> None:
    fighter = Fighter(KAGE, x=300)
    bar = HealthBar(fighter, "left")
    fighter.hp -= 30
    bar.update(0.1)
    assert fighter.hp < bar.trail < fighter.max_hp
    for _ in range(100):
        bar.update(0.1)
    assert bar.trail == fighter.hp


# --- main menu & options ----------------------------------------------------------------
def test_menu_toggles_are_saved(app: Game) -> None:
    from src.game.menu import SettingsScene

    difficulty = DifficultyScene(app)
    difficulty.ai_option.action()
    settings_scene = SettingsScene(app)
    settings_scene.record_option.action()
    loaded = GameOptions.load()
    assert loaded.ai_mode == AIMode.RULES
    assert loaded.record_fights is True
    assert "Regel-KI" in difficulty.ai_option.label


def test_ai_type_is_chosen_in_the_pvai_screen(app: Game) -> None:
    difficulty = DifficultyScene(app)
    difficulty.menu.selected = difficulty.menu.options.index(difficulty.ai_option)
    key(difficulty, pygame.K_RIGHT)
    assert app.options.ai_mode == AIMode.RULES
    key(difficulty, pygame.K_LEFT)
    assert app.options.ai_mode == AIMode.AUTO
    labels = [o.label for o in MainMenuScene(app).menu.options]
    assert not any("KI-Gegner" in label for label in labels)


def test_main_menu_navigation(app: Game) -> None:
    menu = MainMenuScene(app)
    assert menu.menu.options[0].label == "Story"      # story is the first entry
    key(menu, pygame.K_DOWN)
    key(menu, pygame.K_DOWN)
    key(menu, pygame.K_RETURN)
    assert isinstance(app.scene, DifficultyScene)
    key(app.scene, pygame.K_ESCAPE)
    assert isinstance(app.scene, MainMenuScene)


# --- character select -----------------------------------------------------------------
def test_pvp_selection_starts_fight_with_two_keyboards(app: Game) -> None:
    select = CharacterSelectScene(app, GameMode.PVP)
    app.change_scene(select)
    key(select, pygame.K_RIGHT)          # P1 -> Raiko
    key(select, pygame.K_RETURN)
    key(select, pygame.K_RETURN)         # P2 keeps Raiko
    for _ in range(60):
        select.update(1 / 60)
    key(app.scene, pygame.K_RETURN)      # map selection: take the arena
    fight = app.scene
    assert isinstance(fight, FightScene)
    assert fight.player1.stats is RAIKO and fight.player2.stats is RAIKO
    assert isinstance(fight.controller2, KeyboardController)
    assert fight.logger is None          # recording is off in this fixture


def test_escape_in_select_goes_back_one_step(app: Game) -> None:
    select = CharacterSelectScene(app, GameMode.PVP)
    app.change_scene(select)
    key(select, pygame.K_RETURN)
    assert select.picking == 1
    key(select, pygame.K_ESCAPE)
    assert select.picking == 0


def test_rules_mode_forces_rule_ai(app: Game) -> None:
    app.options.ai_mode = AIMode.RULES
    select = CharacterSelectScene(app, GameMode.PVAI)
    select.picking = 2
    select.update(1.0)
    key(app.scene, pygame.K_RETURN)
    fight = app.scene
    assert isinstance(fight.controller2, AIController)
    assert isinstance(fight.controller2.policy, RuleBasedPolicy)
    assert "Regel-KI" in fight.p2_label


def test_recording_creates_logger_for_humans_only(app: Game) -> None:
    app.options.record_fights = True
    select = CharacterSelectScene(app, GameMode.PVAI)
    select.picking = 2
    select.update(1.0)
    key(app.scene, pygame.K_RETURN)
    assert app.scene.logger.recorded_slots == {1}


# --- fight scene ------------------------------------------------------------------------
def make_fight(app: Game, c1: Controller, c2: Controller) -> FightScene:
    fight = FightScene(app, KAGE, KAGE, c1, c2)
    app.change_scene(fight)
    return fight


def skip_intro(fight: FightScene) -> None:
    while fight.rounds.phase == RoundPhase.INTRO:
        fight.update(1 / 60)


def test_pause_freezes_the_fight(app: Game) -> None:
    fight = make_fight(app, Scripted({}), Scripted({}))
    skip_intro(fight)
    key(fight, pygame.K_ESCAPE)
    time_left = fight.rounds.time_left
    for _ in range(120):
        fight.update(1 / 60)
    assert fight.paused
    assert fight.rounds.time_left == time_left
    key(fight, pygame.K_RETURN)          # "Fortsetzen"
    assert not fight.paused


def test_no_control_during_intro(app: Game) -> None:
    walk = {i: FighterInput(right=True) for i in range(1, 60)}
    fight = make_fight(app, Scripted(walk), Scripted({}))
    start = fight.player1.x
    for _ in range(30):
        fight.update(1 / 60)
    assert fight.player1.x == start


def _hit_once(app: Game, defender_input: FighterInput) -> FightScene:
    fight = make_fight(app, Scripted({}), Scripted({}))
    skip_intro(fight)
    fight.player1.x, fight.player2.x = 400, 470
    fight.controller1 = Scripted({1: FighterInput(heavy=True)})
    fight.controller2 = Scripted({i: defender_input for i in range(1, 60)})
    for _ in range(30):
        fight.update(1 / 60)
        if fight.sparks:
            break
    return fight


def test_clean_hit_shakes_screen(app: Game) -> None:
    fight = _hit_once(app, NO_INPUT)
    assert fight.player2.hp < KAGE.max_hp
    assert fight.shake_frames > 0
    fight.draw(app.screen)               # drawing while shaking must work


def test_blocked_hit_does_not_shake(app: Game) -> None:
    fight = _hit_once(app, FighterInput(right=True))   # hold back = block
    assert fight.sparks and fight.sparks[0].blocked
    assert fight.shake_frames == 0


def test_rematch_resets_match(app: Game) -> None:
    fight = make_fight(app, Scripted({}), Scripted({}))
    fight.rounds.wins = [2, 0]
    fight.player2.hp = 0
    result = ResultScene(app, fight)
    app.change_scene(result)
    key(result, pygame.K_RETURN)         # "Revanche"
    assert app.scene is fight
    assert fight.rounds.wins == [0, 0]
    assert fight.player2.hp == KAGE.max_hp


def test_all_screens_draw_without_errors(app: Game) -> None:
    from src.game.menu import ControlsScene
    from src.game.result_scene import ResultScene

    scenes = [MainMenuScene(app), DifficultyScene(app), ControlsScene(app),
              CharacterSelectScene(app, GameMode.PVAI)]
    for scene in scenes:
        for _ in range(3):
            scene.update(1 / 60)
            scene.draw(app.screen)
    fight = make_fight(app, KeyboardController(PLAYER1_KEYS), KeyboardController(PLAYER2_KEYS))
    fight.rounds.wins = [2, 0]
    fight.rounds.match_winner = 0
    result = ResultScene(app, fight)
    result.update(1 / 60)
    result.draw(app.screen)
    fight.paused = True
    fight.draw(app.screen)


def test_fullscreen_menu_entry_toggles_option(app: Game) -> None:
    from src.game.menu import SettingsScene

    menu = SettingsScene(app)
    before = app.options.fullscreen
    menu.fullscreen_option.action()
    assert app.options.fullscreen is not before
    assert ("AN" if app.options.fullscreen else "AUS") in menu.fullscreen_option.label


# --- key binding editor -----------------------------------------------------------------
def test_rebinding_a_key_is_saved_and_used(app: Game) -> None:
    from src.game.menu import ControlsScene

    controls = ControlsScene(app)
    controls.row, controls.col = 7, 0              # special attack of player 1
    key(controls, pygame.K_RETURN)
    assert controls.waiting
    key(controls, pygame.K_q)
    assert not controls.waiting
    assert app.key_bindings()[0].special == pygame.K_q
    assert GameOptions.load().key_bindings[0]["special"] == pygame.K_q


def test_rebinding_swaps_a_key_that_is_already_used(app: Game) -> None:
    from src.game.menu import ControlsScene

    controls = ControlsScene(app)
    controls.assign(0, "light", pygame.K_j)        # J belongs to player 2's light punch
    p1, p2 = app.key_bindings()
    assert p1.light == pygame.K_j
    assert p2.light == pygame.K_f                  # got player 1's old key
    assert "Getauscht" in controls.message


def test_reserved_keys_and_escape_while_listening(app: Game) -> None:
    from src.game.menu import ControlsScene

    controls = ControlsScene(app)
    before = app.key_bindings()
    key(controls, pygame.K_RETURN)
    key(controls, pygame.K_F11)                    # reserved: still listening
    assert controls.waiting
    key(controls, pygame.K_ESCAPE)                 # cancel
    assert not controls.waiting
    assert app.key_bindings() == before


def test_reset_restores_default_bindings(app: Game) -> None:
    from src.controllers.keyboard_controller import DEFAULT_BINDINGS
    from src.game.menu import ControlsScene

    controls = ControlsScene(app)
    controls.assign(1, "jump", pygame.K_SPACE)
    controls.reset()
    assert app.key_bindings() == list(DEFAULT_BINDINGS)


def test_fight_uses_custom_bindings(app: Game) -> None:
    from src.game.menu import ControlsScene

    ControlsScene(app).assign(0, "jump", pygame.K_SPACE)
    select = CharacterSelectScene(app, GameMode.PVP)
    select.picking = 2
    select.update(1.0)
    key(app.scene, pygame.K_RETURN)
    assert app.scene.controller1.bindings.jump == pygame.K_SPACE


# --- map selection ----------------------------------------------------------------------
def test_map_select_sets_the_arena(app: Game) -> None:
    from src.game.graphics.arenas import ARENAS
    from src.game.map_select import MapSelectScene

    select = CharacterSelectScene(app, GameMode.PVP)
    select.picking = 2
    select.update(1.0)
    maps = app.scene
    assert isinstance(maps, MapSelectScene)
    key(maps, pygame.K_RIGHT)
    key(maps, pygame.K_RIGHT)
    maps.update(1 / 60)
    maps.draw(app.screen)
    key(maps, pygame.K_RETURN)
    assert isinstance(app.scene, FightScene)
    assert app.stage.arena is ARENAS[2]
    assert GameOptions.load().arena == 2


def test_escape_in_map_select_returns_to_characters(app: Game) -> None:
    select = CharacterSelectScene(app, GameMode.PVP)
    select.picking = 2
    select.update(1.0)
    key(app.scene, pygame.K_ESCAPE)
    assert app.scene is select
    assert select.picking == 1


# --- random character -------------------------------------------------------------------
def test_random_card_rolls_and_lands_on_a_fighter(app: Game) -> None:
    import random

    from src.game.character_select import RANDOM_INDEX, ROLL_TIME

    select = CharacterSelectScene(app, GameMode.PVP, rng=random.Random(3))
    app.change_scene(select)
    key(select, pygame.K_LEFT)                    # wraps from Kage to the "?" card
    assert select.on_random(0)
    key(select, pygame.K_RETURN)
    assert select.rolling is not None
    target = select.rolling[3]
    seen = set()
    for _ in range(int(ROLL_TIME * 60) + 2):
        select.update(1 / 60)
        seen.add(select.cursors[0])
    assert select.rolling is None
    assert select.cursors[0] == target and select.cursors[0] != RANDOM_INDEX
    assert select.picking == 1
    assert len(seen) > 3                          # the cursor raced over several cards


def test_single_mode_hands_fighter_to_callback(app: Game) -> None:
    chosen = []
    select = CharacterSelectScene(app, GameMode.PVAI, single=True, info=("Turnier",),
                                  on_confirm=chosen.append)
    app.change_scene(select)
    key(select, pygame.K_RIGHT)
    key(select, pygame.K_RETURN)
    for _ in range(60):
        select.update(1 / 60)
    select.draw(app.screen)
    assert chosen == [RAIKO]
