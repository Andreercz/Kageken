"""Application shell of Kageken: window, fixed-step loop and scene switching."""

from __future__ import annotations

import pygame

from src.controllers.keyboard_controller import KeyBindings, bindings_from_options
from src.game import gfx, settings
from src.game.display import create_display
from src.game.graphics.arenas import ARENAS, Arena
from src.game.graphics.stage import Stage
from src.game.scene import Scene
from src.game.settings import GameOptions
from src.game.ui import Fonts
from src.story.progress import StoryProgress

LOGIC_DT = 1.0 / settings.FPS


class Game:
    """Owns the window and clock and runs the currently active scene."""

    def __init__(self) -> None:
        pygame.init()
        self.options = GameOptions.load()
        self.story = StoryProgress.load()     # story mode progress (JSON save)
        self.display = create_display(settings.GAME_TITLE,
                                      (settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT),
                                      fullscreen=self.options.fullscreen)
        self.clock = pygame.time.Clock()
        self.running = True
        self._apply_resolution()
        self.scene: Scene = self._main_menu()

    def _apply_resolution(self) -> None:
        """(Re)build everything that depends on the pixel resolution."""
        gfx.set_scale(self.display.scale)   # e.g. 2 on Retina, 2.67 in fullscreen
        self.screen = self.display.surface
        self.fonts = Fonts()
        old_stage = getattr(self, "stage", None)
        self.stage = Stage(old_stage.arena if old_stage is not None else self.arena)
        if old_stage is not None:
            self.stage.time = old_stage.time
            self.stage.particles = old_stage.particles

    @property
    def arena(self) -> Arena:
        """The arena chosen last (remembered in the options)."""
        return ARENAS[self.options.arena % len(ARENAS)]

    def set_arena(self, index: int, remember: bool = True) -> None:
        """Switch the stage to another arena.

        With ``remember`` the choice is stored in the options (map select);
        modes that pick arenas themselves (tournament, story) pass False.
        """
        arena = ARENAS[index % len(ARENAS)]
        if remember:
            self.options.arena = index % len(ARENAS)
            self.options.save()
        if self.stage.arena is not arena:
            time = self.stage.time
            self.stage = Stage(arena)
            self.stage.time = time

    def key_bindings(self) -> list[KeyBindings]:
        """Current key bindings of both players (custom or default)."""
        return bindings_from_options(self.options.key_bindings)

    def toggle_fullscreen(self) -> None:
        """Switch window/fullscreen and remember the choice."""
        self.options.fullscreen = not self.options.fullscreen
        self.display.set_fullscreen(self.options.fullscreen)
        self.options.save()

    @staticmethod
    def is_fullscreen_key(event: pygame.event.Event) -> bool:
        """F11, or Cmd/Alt + Enter."""
        if event.type != pygame.KEYDOWN:
            return False
        if event.key == pygame.K_F11:
            return True
        modifier = event.mod & (pygame.KMOD_ALT | pygame.KMOD_META)
        return bool(modifier) and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER)

    def _main_menu(self) -> Scene:
        from src.game.menu import MainMenuScene  # avoid import cycle

        return MainMenuScene(self)

    # ---------------------------------------------------------------- control
    def change_scene(self, scene: Scene) -> None:
        """Switch to another scene at the next frame."""
        self.scene = scene

    def go_to_main_menu(self) -> None:
        """Return to the title screen."""
        self.change_scene(self._main_menu())

    def quit(self) -> None:
        """Stop the main loop."""
        self.running = False

    # ------------------------------------------------------------------- loop
    def run(self, max_frames: int | None = None) -> None:
        """Run until the window is closed.

        Rendering follows the monitor, but game logic always advances in
        fixed steps of ``LOGIC_DT`` so fights are deterministic.

        Args:
            max_frames: Optional frame limit (used for headless smoke tests).
        """
        frames = 0
        accumulator = 0.0
        while self.running:
            accumulator += min(self.clock.tick(settings.FPS) / 1000.0, 0.1)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif self.is_fullscreen_key(event):
                    self.toggle_fullscreen()
                else:
                    self.scene.handle_event(event)
            while accumulator >= LOGIC_DT:
                self.stage.update(LOGIC_DT)
                self.scene.update(LOGIC_DT)
                accumulator -= LOGIC_DT
            if self.display.poll_resize():
                self._apply_resolution()
            self.scene.draw(self.screen)
            self.display.present()
            frames += 1
            if max_frames is not None and frames >= max_frames:
                self.running = False
        self.scene.close()
        self.display.close()
        pygame.quit()
