"""The game window: sharp HiDPI (Retina) output, resizing and fullscreen.

pygame's own window runs at "1 pixel per point". On a Retina display macOS
then stretches the picture to twice its size, which makes everything blurry.
:class:`HiDPIDisplay` opens the window through SDL directly with the
``ALLOW_HIGHDPI`` flag. The game draws into a pixel surface of full
resolution, which is uploaded to the window as a texture every frame.

The picture always keeps the 16:9 format of the logical screen; on other
formats (e.g. a 16:10 MacBook in fullscreen) black bars fill the rest
("letterboxing"). Whenever the window size changes, :meth:`Display.poll_resize`
reports it so the game can redraw its art at the new resolution.

If the SDL route is not available (other SDL build, headless tests),
:func:`create_display` falls back to the classic pygame window. Set the
environment variable ``KAGEKEN_NO_HIDPI=1`` to force the fallback.
"""

from __future__ import annotations

import ctypes
import glob
import os
import sys
from abc import ABC, abstractmethod
from pathlib import Path

import pygame

SDL_WINDOWPOS_CENTERED = 0x2FFF0000
SDL_WINDOW_SHOWN = 0x00000004
SDL_WINDOW_RESIZABLE = 0x00000020
SDL_WINDOW_ALLOW_HIGHDPI = 0x00002000
SDL_WINDOW_FULLSCREEN_DESKTOP = 0x00001001
SDL_RENDERER_ACCELERATED = 0x00000002
SDL_PIXELFORMAT_RGB888 = 0x16161804      # XRGB, 32 bit
SDL_TEXTUREACCESS_STREAMING = 1
SURFACE_MASKS = (0x00FF0000, 0x0000FF00, 0x000000FF, 0)


class SDLRect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int),
                ("w", ctypes.c_int), ("h", ctypes.c_int)]


def fit(logical: tuple[int, int], output: tuple[int, int]
        ) -> tuple[float, tuple[int, int], tuple[int, int]]:
    """Largest scale at which ``logical`` fits into ``output``.

    Returns ``(scale, pixel_size, offset)``; the offset centres the picture.
    """
    scale = min(output[0] / logical[0], output[1] / logical[1])
    size = (max(1, round(logical[0] * scale)), max(1, round(logical[1] * scale)))
    offset = ((output[0] - size[0]) // 2, (output[1] - size[1]) // 2)
    return scale, size, offset


class Display(ABC):
    """A window plus the pixel surface the game draws into."""

    surface: pygame.Surface
    scale: float
    fullscreen: bool

    @abstractmethod
    def present(self) -> None:
        """Show the finished frame."""

    @abstractmethod
    def set_fullscreen(self, on: bool) -> None:
        """Switch between window and fullscreen."""

    @abstractmethod
    def poll_resize(self) -> bool:
        """Adapt to a changed window size. True if ``surface``/``scale`` changed."""

    def close(self) -> None:
        """Release window resources."""


class PygameDisplay(Display):
    """Classic pygame window (fallback); fullscreen uses letterboxing."""

    def __init__(self, title: str, size: tuple[int, int], fullscreen: bool = False,
                 headless: bool = False) -> None:
        pygame.display.set_caption(title)
        self.logical = size
        self.headless = headless
        self.fullscreen = False
        self.window = pygame.display.set_mode(size)
        self.surface = self.window
        self.scale = 1.0
        self.offset = (0, 0)
        self._changed = False
        if fullscreen:
            self.set_fullscreen(True)

    def set_fullscreen(self, on: bool) -> None:
        if self.headless or on == self.fullscreen:
            return
        self.fullscreen = on
        if on:
            self.window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            self.scale, size, self.offset = fit(self.logical, self.window.get_size())
            self.surface = pygame.Surface(size)
        else:
            self.window = pygame.display.set_mode(self.logical)
            self.surface, self.scale, self.offset = self.window, 1.0, (0, 0)
        pygame.mouse.set_visible(not on)
        self._changed = True

    def poll_resize(self) -> bool:
        changed, self._changed = self._changed, False
        return changed

    def present(self) -> None:
        if self.surface is not self.window:
            self.window.fill((0, 0, 0))
            self.window.blit(self.surface, self.offset)
        pygame.display.flip()


def _find_sdl_library() -> str | None:
    """Path of the SDL2 library bundled with pygame (the one already loaded)."""
    base = Path(pygame.__file__).parent
    patterns = [
        base / ".dylibs" / "libSDL2-2*.dylib",           # macOS wheels
        base / "SDL2.dll",                               # Windows wheels
        base.parent / "pygame.libs" / "libSDL2-2*.so*",  # Linux wheels
    ]
    for pattern in patterns:
        found = glob.glob(str(pattern))
        if found:
            return found[0]
    return None


class HiDPIDisplay(Display):
    """Resizable SDL window with full pixel resolution, filled from a pygame surface."""

    def __init__(self, title: str, size: tuple[int, int], sdl: ctypes.CDLL,
                 fullscreen: bool = False) -> None:
        self.sdl = sdl
        self.logical = size
        self.fullscreen = False
        self.texture: int | None = None
        self.renderer: int | None = None
        self._declare_functions()
        self.window = sdl.SDL_CreateWindow(
            title.encode(), SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED, size[0], size[1],
            SDL_WINDOW_SHOWN | SDL_WINDOW_ALLOW_HIGHDPI | SDL_WINDOW_RESIZABLE)
        if not self.window:
            raise RuntimeError("SDL_CreateWindow failed")
        self.renderer = sdl.SDL_CreateRenderer(self.window, -1, SDL_RENDERER_ACCELERATED)
        if not self.renderer:
            self.close()
            raise RuntimeError("SDL_CreateRenderer failed")
        self.output = (0, 0)
        if not self.poll_resize():
            self.close()
            raise RuntimeError("SDL_CreateTexture failed")
        sdl.SDL_RaiseWindow(self.window)
        if fullscreen:
            self.set_fullscreen(True)

    def _declare_functions(self) -> None:
        s, vp, i, u32 = self.sdl, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32
        s.SDL_CreateWindow.restype = vp
        s.SDL_CreateWindow.argtypes = [ctypes.c_char_p, i, i, i, i, u32]
        s.SDL_CreateRenderer.restype = vp
        s.SDL_CreateRenderer.argtypes = [vp, i, u32]
        s.SDL_GetRendererOutputSize.argtypes = [vp, ctypes.POINTER(i), ctypes.POINTER(i)]
        s.SDL_CreateTexture.restype = vp
        s.SDL_CreateTexture.argtypes = [vp, u32, i, i, i]
        s.SDL_UpdateTexture.argtypes = [vp, vp, vp, i]
        s.SDL_SetRenderDrawColor.argtypes = [vp, ctypes.c_uint8, ctypes.c_uint8,
                                             ctypes.c_uint8, ctypes.c_uint8]
        s.SDL_RenderClear.argtypes = [vp]
        s.SDL_RenderCopy.argtypes = [vp, vp, vp, ctypes.POINTER(SDLRect)]
        s.SDL_RenderPresent.argtypes = [vp]
        s.SDL_RaiseWindow.argtypes = [vp]
        s.SDL_SetWindowFullscreen.argtypes = [vp, u32]
        s.SDL_ShowCursor.argtypes = [i]
        s.SDL_DestroyTexture.argtypes = [vp]
        s.SDL_DestroyRenderer.argtypes = [vp]
        s.SDL_DestroyWindow.argtypes = [vp]

    def _output_size(self) -> tuple[int, int]:
        w, h = ctypes.c_int(), ctypes.c_int()
        self.sdl.SDL_GetRendererOutputSize(self.renderer, ctypes.byref(w), ctypes.byref(h))
        return w.value, h.value

    def poll_resize(self) -> bool:
        output = self._output_size()
        if output == self.output or output[0] <= 0 or output[1] <= 0:
            return False
        scale, size, offset = fit(self.logical, output)
        texture = self.sdl.SDL_CreateTexture(self.renderer, SDL_PIXELFORMAT_RGB888,
                                             SDL_TEXTUREACCESS_STREAMING, *size)
        if not texture:
            return False
        if self.texture:
            self.sdl.SDL_DestroyTexture(self.texture)
        self.texture = texture
        self.output = output
        self.scale = scale
        self.dest = SDLRect(offset[0], offset[1], size[0], size[1])
        self.surface = pygame.Surface(size, 0, 32, SURFACE_MASKS)
        return True

    def set_fullscreen(self, on: bool) -> None:
        if on == self.fullscreen:
            return
        self.fullscreen = on
        self.sdl.SDL_SetWindowFullscreen(self.window, SDL_WINDOW_FULLSCREEN_DESKTOP if on else 0)
        self.sdl.SDL_ShowCursor(0 if on else 1)

    def present(self) -> None:
        surf = self.surface
        self.sdl.SDL_UpdateTexture(self.texture, None, surf._pixels_address,  # noqa: SLF001
                                   surf.get_pitch())
        self.sdl.SDL_SetRenderDrawColor(self.renderer, 0, 0, 0, 255)
        self.sdl.SDL_RenderClear(self.renderer)
        self.sdl.SDL_RenderCopy(self.renderer, self.texture, None, ctypes.byref(self.dest))
        self.sdl.SDL_RenderPresent(self.renderer)

    def close(self) -> None:
        if self.texture:
            self.sdl.SDL_DestroyTexture(self.texture)
            self.texture = None
        if self.renderer:
            self.sdl.SDL_DestroyRenderer(self.renderer)
            self.renderer = None
        if getattr(self, "window", None):
            self.sdl.SDL_DestroyWindow(self.window)
            self.window = None


def create_display(title: str, size: tuple[int, int], fullscreen: bool = False) -> Display:
    """Open the sharpest window available (``pygame.init()`` must be called)."""
    headless = os.environ.get("SDL_VIDEODRIVER", "") in ("dummy", "offscreen")
    if not headless and not os.environ.get("KAGEKEN_NO_HIDPI"):
        library = _find_sdl_library()
        if library is not None:
            try:
                return HiDPIDisplay(title, size, ctypes.CDLL(library), fullscreen)
            except (OSError, AttributeError, RuntimeError) as error:
                print(f"[Kageken] HiDPI nicht verfügbar ({error}), normales Fenster.",
                      file=sys.stderr)
    return PygameDisplay(title, size, fullscreen=fullscreen, headless=headless)
