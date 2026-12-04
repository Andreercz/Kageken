"""The animated arena behind fights and menus.

The static scenery of the chosen :class:`~src.game.graphics.arenas.Arena` is
rendered once into a surface; only the weather particles (petals, snow,
embers, rain …) and the lantern flicker are animated every frame.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass

import pygame

from src.game import gfx, settings
from src.game.graphics.arenas import ARENAS, Arena, build_scenery
from src.game.graphics.effects import glow

W, H = settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT
GROUND = settings.GROUND_Y

# per particle kind: (count, speed x range, speed y range, size range)
PARTICLE_SETUP: dict[str, tuple[int, tuple[float, float], tuple[float, float],
                                tuple[float, float]]] = {
    "petals": (46, (-38, -14), (26, 52), (2.5, 4.5)),
    "leaves": (34, (-60, -20), (30, 60), (3.0, 5.0)),
    "maple": (40, (-70, -25), (28, 56), (3.5, 5.5)),
    "snow": (90, (-24, 8), (30, 70), (1.2, 3.2)),
    "embers": (50, (-12, 12), (-90, -40), (1.0, 2.6)),
    "rain": (110, (-160, -130), (720, 900), (8.0, 14.0)),
    "dust": (40, (-140, -60), (-6, 6), (0.8, 2.0)),
    "fireflies": (24, (-18, 18), (-14, 14), (1.6, 2.6)),
    "none": (0, (0, 0), (0, 0), (1, 1)),
}


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    phase: float
    size: float


class Stage:
    """Animated background of one arena, shared by menus and fights."""

    def __init__(self, arena: Arena | None = None, seed: int = 1) -> None:
        self.arena = arena or ARENAS[0]
        self.scenery = build_scenery(self.arena)
        self._dimmed: dict[int, pygame.Surface] = {}
        self.time = 0.0
        self.rng = random.Random(seed)
        count = PARTICLE_SETUP.get(self.arena.particles, PARTICLE_SETUP["none"])[0]
        self.particles = [self._new_particle(initial=True) for _ in range(count)]

    @property
    def petals(self) -> list[Particle]:
        """Old name of :attr:`particles` (kept for compatibility)."""
        return self.particles

    def _new_particle(self, initial: bool = False) -> Particle:
        kind = self.arena.particles
        _, (vx0, vx1), (vy0, vy1), (s0, s1) = PARTICLE_SETUP.get(kind, PARTICLE_SETUP["none"])
        rng = self.rng
        if kind == "embers":
            y = rng.uniform(0, H) if initial else rng.uniform(H - 40, H + 20)
            x = rng.uniform(0, W)
        elif kind == "dust":
            x = rng.uniform(0, W) if initial else rng.uniform(W, W + 60)
            y = rng.uniform(GROUND - 160, H)
        elif kind == "fireflies":
            x, y = rng.uniform(0, W), rng.uniform(GROUND - 200, GROUND - 10)
        else:
            x = rng.uniform(-40, W + 160)
            y = rng.uniform(-H, GROUND) if initial else rng.uniform(-60, -10)
        return Particle(x, y, rng.uniform(vx0, vx1), rng.uniform(vy0, vy1),
                        rng.uniform(0, math.tau), rng.uniform(s0, s1))

    def update(self, dt: float) -> None:
        self.time += dt
        kind = self.arena.particles
        for i, p in enumerate(self.particles):
            sway = math.sin(self.time * 1.7 + p.phase)
            if kind == "fireflies":
                p.vx += math.sin(self.time * 0.9 + p.phase * 3) * 30 * dt
                p.vy += math.cos(self.time * 1.1 + p.phase * 2) * 30 * dt
                p.vx, p.vy = max(-30, min(30, p.vx)), max(-24, min(24, p.vy))
            p.x += (p.vx + (sway * 18 if kind not in ("rain", "dust") else 0)) * dt
            p.y += p.vy * dt
            gone = p.y > H + 20 or p.x < -60 or p.x > W + 200
            if kind == "embers":
                gone = p.y < -20
            elif kind == "fireflies":
                gone = not (-30 < p.x < W + 30 and GROUND - 260 < p.y < GROUND + 10)
            if gone:
                self.particles[i] = self._new_particle()

    def _scenery_for(self, dim: int) -> pygame.Surface:
        """Static scenery, darkened by ``dim`` (0..255) - cached per value."""
        if dim <= 0:
            return self.scenery
        image = self._dimmed.get(dim)
        if image is None:
            k = 255 - dim
            image = self.scenery.copy()
            image.fill((k, k, k), special_flags=pygame.BLEND_MULT)
            self._dimmed[dim] = image
        return image

    def draw(self, surface: pygame.Surface, dim: int = 0) -> None:
        """Draw the arena; ``dim`` darkens it for menus (much cheaper than an overlay)."""
        k = 1 - dim / 255
        surface.blit(self._scenery_for(dim), (0, 0))  # already in pixels
        for i, (x, y) in enumerate(self.arena.lights):
            t = self.time
            flicker = 0.75 + 0.25 * math.sin(t * 7.3 + i * 1.9) * math.sin(t * 3.1 + i)
            glow(surface, (x, y + 11), 30 * flicker + 10, self.arena.light_color,
                 int(120 * flicker * k))
        self._draw_particles(surface, k)

    def _draw_particles(self, surface: pygame.Surface, k: float) -> None:
        kind = self.arena.particles
        light, dark = self.arena.particle_colors

        def tint(color: tuple[int, int, int]) -> tuple[int, int, int]:
            return (int(color[0] * k), int(color[1] * k), int(color[2] * k))

        for p in self.particles:
            flutter = abs(math.sin(self.time * 4 + p.phase))
            if kind == "rain":
                gfx.line(surface, tint(light), (p.x, p.y),
                         (p.x + p.vx * 0.016, p.y + p.size), 1)
            elif kind == "snow" or kind == "dust":
                gfx.circle(surface, tint(light if p.phase > math.pi else dark), (p.x, p.y), p.size)
            elif kind == "embers":
                blink = 0.5 + 0.5 * math.sin(self.time * 9 + p.phase * 4)
                color = light if blink > 0.5 else dark
                gfx.circle(surface, tint(color), (p.x, p.y), p.size * (0.6 + 0.4 * blink))
            elif kind == "fireflies":
                blink = max(0.0, math.sin(self.time * 2.2 + p.phase * 5))
                if blink > 0.05:
                    glow(surface, (p.x, p.y), 10 * blink + 3, light, int(150 * blink * k))
                    gfx.circle(surface, tint((255, 255, 220)), (p.x, p.y), p.size * blink)
            else:   # petals, leaves, maple: flat fluttering shapes
                w = p.size * 2 * (0.35 + 0.65 * flutter)
                h = p.size * (1.4 if kind == "petals" else 1.1)
                color = light if flutter > 0.5 else dark
                gfx.ellipse(surface, tint(color), (p.x - w / 2, p.y - h / 2, w, h))
