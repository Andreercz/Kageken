"""One player against several CPU enemies at once (story mode levels).

Enemies enter in waves from both screen edges (see :mod:`wave_manager`).
Only the ``max_attackers`` enemies closest to the player may attack at the
same time; the others keep their distance - like in classic beat 'em ups,
so a crowd stays fair. Attacking enemies also take turns: after one of them
starts an attack, the others wait for :data:`ATTACK_GAP` seconds. Between
waves the player recovers some health. Every enemy has a small health bar
above its head, bosses get a big one at the top of the screen.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import pygame

from src.controllers.ai_controller import AIController
from src.controllers.base import NO_INPUT, Controller, FighterInput
from src.controllers.keyboard_controller import KeyboardController
from src.game import gfx, settings
from src.game.combat import resolve_combat, separate_fighters
from src.game.fighter import Fighter
from src.game.graphics.effects import draw_speed_lines, glow
from src.game.menu import MenuOption, OptionList, dim_surface
from src.game.opponents import cpu_controller
from src.game.projectile import Projectile
from src.game.scene import Scene
from src.game.ui import (
    GOLD,
    MUTED,
    TEXT,
    ComboDisplay,
    HealthBar,
    HitSpark,
    draw_banner,
    draw_center_text,
    draw_combo_list,
    draw_hud_backdrop,
    draw_panel,
    draw_text,
    hp_color,
)
from src.game.wave_manager import EnemyBrain, EnemySpec, Side, WaveManager, WavePhase

if TYPE_CHECKING:
    from src.game.game import Game

ATTACK_GAP = 0.9            # after an enemy starts an attack the others wait this long
WAVE_HEAL = 0.35            # share of max HP restored before every further wave
BOSS_WAVE_HEAL = 0.5        # ... and before a wave with a (mini-)boss
BANNER_TIME = 1.6           # seconds of the "PHASE 2" banner
ENEMY_FADE = 1.3            # seconds a defeated enemy stays on the floor
END_DELAY = 2.0             # seconds of "LEVEL GESCHAFFT" / "NIEDERLAGE" banner
HITSTOP_FRAMES = 4
KEEP_AWAY = 150.0           # waiting enemies stay this far from the player
SPAWN_X = {Side.LEFT: 40.0, Side.RIGHT: settings.SCREEN_WIDTH - 40.0}
KO_COLOR = (220, 40, 60)


@dataclass(frozen=True)
class WaveResult:
    """Outcome of a level, handed to ``on_finish``."""

    won: bool
    hp_ratio: float          # remaining player HP, 0..1
    time: float              # seconds from the start until the end
    defeated: int            # enemies beaten


@dataclass
class Enemy:
    """An enemy on the field: fighter, its AI and spawn data."""

    fighter: Fighter
    controller: AIController
    spec: EnemySpec
    gone: float = 0.0        # time lying defeated on the floor
    trail_hp: float = 0.0    # delayed HP for the white damage trail
    brain: EnemyBrain | None = None
    enraged: bool = False

    @property
    def active(self) -> bool:
        return not self.fighter.is_ko


class WaveFightScene(Scene):
    """A story level: survive all waves."""

    def __init__(self, app: Game, player_stats: object, waves: Sequence[Sequence[EnemySpec]],
                 *, title: str = "", on_finish: Callable[[WaveResult], None] | None = None,
                 on_quit: Callable[[], None] | None = None, max_attackers: int = 2,
                 time_goal: float | None = None, rng: random.Random | None = None,
                 player_controller: Controller | None = None) -> None:
        super().__init__(app)
        from src.game.characters import CharacterStats

        assert isinstance(player_stats, CharacterStats)
        self.player_stats = player_stats
        self.waves_data = [list(w) for w in waves]
        self.title = title
        self.on_finish = on_finish
        self.on_quit = on_quit or app.go_to_main_menu
        self.max_attackers = max_attackers
        self.time_goal = time_goal          # seconds for the third star (shown in the HUD)
        self.player_controller = player_controller   # None = keyboard (AI for balancing)
        self.rng = rng or random.Random()
        self.pause_menu = OptionList([
            MenuOption("Fortsetzen", self.resume),
            MenuOption("Level neu starten", self.restart),
            MenuOption("Aufgeben", self.quit),
        ])
        self.restart()

    # --------------------------------------------------------------- control
    def restart(self) -> None:
        """(Re)start the level from the first wave."""
        self.player = Fighter(self.player_stats, x=settings.SCREEN_WIDTH / 2, facing=1)
        self.controller: Controller = (self.player_controller
                                       or KeyboardController(self.app.key_bindings()[0]))
        self.controller.reset()
        self.health_bar = HealthBar(self.player, "left")
        self.combo = ComboDisplay("left")
        self.waves = WaveManager(self.waves_data)
        self.enemies: list[Enemy] = []
        self.projectiles: list[Projectile] = []
        self.sparks: list[HitSpark] = []
        self.spawn_fx: list[tuple[float, int, float]] = []   # x, direction, age
        self.elapsed = 0.0
        self.hitstop = 0
        self.end_timer = 0.0
        self.result: WaveResult | None = None
        self.paused = False
        self.banner: tuple[str, float] | None = None   # text, remaining seconds
        self.attack_gap = 0.0               # time until another enemy may start an attack
        self.healed = 0                     # HP restored before the current wave
        self.heal_timer = 0.0
        self.time = 0.0

    def resume(self) -> None:
        self.paused = False

    def quit(self) -> None:
        self.paused = False
        self.on_quit()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if self.paused:
            if event.key == pygame.K_ESCAPE:
                self.resume()
            else:
                self.pause_menu.handle_event(event)
        elif event.key == pygame.K_ESCAPE and self.result is None:
            self.paused = True
            self.pause_menu.selected = 0

    # --------------------------------------------------------------- queries
    @property
    def active_enemies(self) -> list[Enemy]:
        return [e for e in self.enemies if e.active]

    @property
    def defeated(self) -> int:
        """Number of enemies beaten so far."""
        return self.waves.spawned_total - len(self.active_enemies)

    @property
    def boss(self) -> Enemy | None:
        """The (mini-)boss currently on the field, if any."""
        return next((e for e in self.enemies if e.spec.is_boss), None)

    def attackers(self) -> set[int]:
        """Indices (into ``enemies``) of the enemies allowed to attack now."""
        active = [(abs(e.fighter.x - self.player.x), i) for i, e in enumerate(self.enemies)
                  if e.active and not e.spec.is_boss]
        active.sort()
        bosses = {i for i, e in enumerate(self.enemies) if e.active and e.spec.is_boss}
        free = max(0, self.max_attackers - len(bosses))   # bosses always attack
        return bosses | {i for _, i in active[:free]}

    # ---------------------------------------------------------------- update
    def spawn(self, spec: EnemySpec) -> Enemy:
        """Put an enemy on the field at its screen edge."""
        x = SPAWN_X[spec.side]
        fighter = Fighter(spec.stats, x=x, facing=1 if spec.side == Side.LEFT else -1)
        controller, _ = cpu_controller(self.app.options, spec.difficulty, announce=False)
        controller.bind(fighter, self.player, self)
        brain = spec.brain() if spec.brain is not None else None
        enemy = Enemy(fighter, controller, spec, trail_hp=fighter.hp, brain=brain)
        self.enemies.append(enemy)
        self.spawn_fx.append((x, 1 if spec.side == Side.LEFT else -1, 0.0))
        return enemy

    def update(self, dt: float) -> None:
        if self.paused:
            return
        self.time += dt
        self.heal_timer = max(0.0, self.heal_timer - dt)
        if self.banner is not None:
            text, left = self.banner
            self.banner = (text, left - dt) if left > dt else None
        self.health_bar.update(dt)
        victim = max((e.fighter for e in self.enemies), key=lambda f: f.combo_hits,
                     default=None)
        if victim is not None:
            self.combo.update(dt, victim.combo_hits, victim.last_hit_by)
        self.player.victorious = self.result is not None and self.result.won
        for spark in self.sparks:
            spark.update()
        self.sparks = [s for s in self.sparks if s.alive]
        self.spawn_fx = [(x, d, age + dt) for x, d, age in self.spawn_fx if age < 0.5]
        for enemy in self.enemies:
            enemy.trail_hp = max(enemy.fighter.hp, enemy.trail_hp - 40 * dt)

        if self.result is not None:
            self.end_timer += dt
            self._step(dt, allow_input=False)
            if self.end_timer >= END_DELAY and self.on_finish is not None:
                callback, self.on_finish = self.on_finish, None
                callback(self.result)
            return
        if self.hitstop > 0:
            self.hitstop -= 1
            return

        self.elapsed += dt
        wave_before = self.waves.wave_index
        for spec in self.waves.update(dt, len(self.active_enemies)):
            self.spawn(spec)
        if self.waves.wave_index != wave_before:
            self._heal_between_waves()
        self._step(dt, allow_input=True)

        if self.player.is_ko:
            self._finish(won=False)
        elif self.waves.cleared:
            self._finish(won=True)

    def _finish(self, won: bool) -> None:
        ratio = max(0.0, self.player.hp / self.player.stats.max_hp)
        self.result = WaveResult(won, ratio if won else 0.0, self.elapsed, self.defeated)
        self.end_timer = 0.0

    def _step(self, dt: float, allow_input: bool) -> None:
        player = self.player
        inp = self.controller.get_input()
        if not allow_input or player.is_ko:
            inp = NO_INPUT
        targets = self.active_enemies
        if targets:
            nearest = min(targets, key=lambda e: abs(e.fighter.x - player.x))
            player.face_towards(nearest.fighter.x)
            self.controller.bind(player, nearest.fighter, self)   # AI player: nearest foe
        player.update(inp, dt)

        allowed = self.attackers()
        self.attack_gap = max(0.0, self.attack_gap - dt)
        for i, enemy in enumerate(self.enemies):
            f = enemy.fighter
            enemy_input = enemy.controller.get_input()
            if not allow_input or player.is_ko:
                enemy_input = NO_INPUT
            elif i not in allowed:
                enemy_input = self._wait_input(f, enemy_input)
            elif self.attack_gap > 0:
                enemy_input = replace(enemy_input, light=False, heavy=False, kick=False,
                                      special=False)       # wait for its turn
            was_attacking = f.is_attacking
            f.face_towards(player.x)
            f.update(enemy_input, dt)
            if f.is_attacking and not was_attacking:
                self.attack_gap = ATTACK_GAP
            if enemy.brain is not None and enemy.active:
                self._think(enemy)

        fighters = [player] + [e.fighter for e in self.enemies if e.active]
        for a_index, a in enumerate(fighters):
            for b in fighters[a_index + 1:]:
                separate_fighters(a, b)

        self.projectiles += player.pop_projectiles()
        for enemy in self.enemies:
            self.projectiles += enemy.fighter.pop_projectiles()
        for projectile in self.projectiles:
            projectile.update(dt)
        if allow_input:
            self._resolve_hits()
        self.projectiles = [p for p in self.projectiles if p.alive]
        self._remove_defeated(dt)

    def _heal_between_waves(self) -> None:
        """A short breather: restore part of the player's health."""
        player = self.player
        if player.is_ko:
            return
        before = player.hp
        boss_wave = any(e.is_boss for e in self.waves.waves[self.waves.wave_index])
        heal = BOSS_WAVE_HEAL if boss_wave else WAVE_HEAL
        player.hp = min(float(player.stats.max_hp), player.hp + player.stats.max_hp * heal)
        self.healed = round(player.hp - before)
        self.heal_timer = BANNER_TIME if self.healed > 0 else 0.0

    def _think(self, enemy: Enemy) -> None:
        """Let a boss switch its attack pattern or enter phase 2."""
        assert enemy.brain is not None
        f = enemy.fighter
        stats, event = enemy.brain.update(f.special_cooldown, f.hp / f.stats.max_hp,
                                          f.is_attacking)
        if stats is not None:
            f.change_stats(stats)
        if event == "enrage":
            enemy.enraged = True
            name = (enemy.spec.title or f.stats.name).upper()
            self.banner = (f"{name} WIRD WÜTEND!", BANNER_TIME)
            self.spawn_fx.append((f.x, f.facing, 0.0))

    def _wait_input(self, fighter: Fighter, inp: FighterInput) -> FighterInput:
        """An enemy without attack token: no attacks, keep some distance."""
        calm = replace(inp, light=False, heavy=False, kick=False, special=False)
        gap = fighter.x - self.player.x
        if abs(gap) < KEEP_AWAY:
            away_right = gap > 0
            return replace(calm, left=not away_right, right=away_right)
        return calm

    def _resolve_hits(self) -> None:
        player = self.player
        for enemy in self.enemies:
            if not enemy.active:
                continue
            f = enemy.fighter
            shots = [p for p in self.projectiles if p.owner is player or p.owner is f]
            for event in resolve_combat(player, f, shots):
                self.sparks.append(HitSpark(*event.position, blocked=event.blocked))
                self.hitstop = max(self.hitstop, 2 if event.blocked else HITSTOP_FRAMES)

    def _remove_defeated(self, dt: float) -> None:
        for enemy in list(self.enemies):
            if enemy.fighter.is_ko and enemy.fighter.on_ground:
                enemy.gone += dt
                if enemy.gone >= ENEMY_FADE:
                    self.enemies.remove(enemy)

    # ------------------------------------------------------------------ draw
    def draw(self, surface: pygame.Surface) -> None:
        self.app.stage.draw(surface)
        for x, direction, age in self.spawn_fx:
            glow(surface, (x, settings.GROUND_Y - 60), 50 + 60 * age, (220, 200, 255),
                 int(160 * (1 - age / 0.5)))
            draw_speed_lines(surface, (x, settings.GROUND_Y - 60), direction, (230, 220, 255))
        for enemy in self.enemies:
            if enemy.enraged and enemy.active:
                f = enemy.fighter
                pulse = 0.5 + 0.5 * math.sin(self.time * 8)
                glow(surface, (f.x, f.y - f.stats.height * 0.5), f.stats.height * 0.8,
                     (255, 60, 60), int(70 + 60 * pulse))
        fighters = [e.fighter for e in self.enemies] + [self.player]
        for fighter in sorted(fighters, key=lambda f: (not f.is_ko, f.is_attacking)):
            fighter.draw(surface)
        for projectile in self.projectiles:
            projectile.draw(surface)
        for spark in self.sparks:
            spark.draw(surface)
        for enemy in self.enemies:
            if not enemy.spec.is_boss or enemy.spec.rank == "miniboss":
                self._draw_enemy_bar(surface, enemy)
        self._draw_hud(surface)
        self._draw_announcement(surface)
        if self.paused:
            self._draw_pause(surface)

    def _draw_enemy_bar(self, surface: pygame.Surface, enemy: Enemy) -> None:
        f = enemy.fighter
        if f.is_ko:
            return
        big = enemy.spec.rank == "miniboss"
        width = 76 if big else 54
        x = f.x - width / 2
        y = f.y - f.stats.height - (34 if big else 22)
        ratio = max(0.0, f.hp / f.stats.max_hp)
        trail = max(0.0, enemy.trail_hp / f.stats.max_hp)
        gfx.rect(surface, (12, 8, 18), (x - 2, y - 2, width + 4, 10), border_radius=3)
        gfx.rect(surface, (240, 240, 240), (x, y, width * trail, 6), border_radius=2)
        gfx.rect(surface, hp_color(ratio), (x, y, width * ratio, 6), border_radius=2)
        if big:
            draw_text(surface, enemy.spec.title or f.stats.name, self.app.fonts.tiny, GOLD,
                      outline=1, midbottom=(f.x, y - 2))

    def _draw_hud(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        draw_hud_backdrop(surface)
        self.health_bar.draw(surface, fonts.medium, fonts.small)
        self.combo.draw(surface, fonts)
        boss = self.boss
        if boss is not None and boss.spec.rank == "boss":
            self._draw_boss_bar(surface, boss)
        else:
            right = settings.SCREEN_WIDTH - 24
            draw_text(surface, f"WELLE {self.waves.wave_number} / {self.waves.total_waves}",
                      fonts.menu, TEXT, outline=1.5, topright=(right, 16))
            left = self.waves.total_enemies - self.defeated
            draw_text(surface, f"Gegner übrig: {max(0, left)}", fonts.small, MUTED,
                      outline=1, topright=(right, 50))
        minutes, seconds = divmod(int(self.elapsed), 60)
        in_time = self.time_goal is None or self.elapsed < self.time_goal
        draw_text(surface, f"{minutes}:{seconds:02d}", fonts.menu, GOLD if in_time else MUTED,
                  outline=1.5, midtop=(settings.SCREEN_WIDTH // 2, 14))
        right = settings.SCREEN_WIDTH - 24
        if self.title:
            draw_text(surface, self.title.upper(), fonts.tiny, MUTED, outline=1,
                      topright=(right, 74))
        if self.time_goal is not None:
            goal_m, goal_s = divmod(int(self.time_goal), 60)
            text = f"3 Sterne: unter {goal_m}:{goal_s:02d}" if in_time else "Zeitziel verpasst"
            draw_text(surface, text, fonts.tiny, GOLD if in_time else (150, 120, 130),
                      outline=1, topright=(right, 90))
        draw_text(surface, "ESC Pause   ·   F11 Vollbild", fonts.tiny, (130, 120, 150),
                  bottomleft=(12, settings.SCREEN_HEIGHT - 8))

    def _draw_boss_bar(self, surface: pygame.Surface, boss: Enemy) -> None:
        fonts = self.app.fonts
        f = boss.fighter
        width, x, y = 360, settings.SCREEN_WIDTH - 384, 30
        ratio = max(0.0, f.hp / f.stats.max_hp)
        trail = max(0.0, boss.trail_hp / f.stats.max_hp)
        draw_text(surface, (boss.spec.title or f.stats.name).upper(), fonts.menu, KO_COLOR,
                  outline=2, bottomright=(x + width, y - 2))
        gfx.rect(surface, (12, 8, 18), (x - 3, y - 3, width + 6, 22), border_radius=5)
        gfx.rect(surface, (60, 20, 30), (x, y, width, 16), border_radius=4)
        gfx.rect(surface, (250, 240, 240), (x + width * (1 - trail), y, width * trail, 16),
                 border_radius=4)
        gfx.rect(surface, (200, 30, 50), (x + width * (1 - ratio), y, width * ratio, 16),
                 border_radius=4)
        wave = f"WELLE {self.waves.wave_number} / {self.waves.total_waves}"
        if boss.enraged:
            wave = "PHASE 2   ·   " + wave
        draw_text(surface, wave, fonts.tiny, KO_COLOR if boss.enraged else MUTED,
                  topright=(x + width, y + 22))

    def _draw_announcement(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        if self.result is not None:
            if self.result.won:
                draw_banner(surface, 232, 120)
                draw_center_text(surface, "LEVEL GESCHAFFT!", fonts.large, GOLD, 200)
            else:
                draw_banner(surface, 232, 120, KO_COLOR)
                draw_center_text(surface, "NIEDERLAGE", fonts.large, KO_COLOR, 200)
            return
        if self.banner is not None:
            text, left = self.banner
            draw_banner(surface, 232, 80, KO_COLOR)
            draw_center_text(surface, text, fonts.medium, KO_COLOR, 212)
            return
        w = self.waves
        if w.phase == WavePhase.INTRO:
            pulse = 0.5 + 0.5 * math.sin(w.timer * 10)
            bosses = [e for e in w.waves[w.wave_index] if e.is_boss]
            draw_banner(surface, 240 if bosses else 232, 132 if bosses else 96,
                        KO_COLOR if bosses else GOLD)
            text = "LETZTE WELLE" if w.is_last_wave and w.total_waves > 1 else \
                f"WELLE {w.wave_number}"
            draw_center_text(surface, text, fonts.large, GOLD, 196)
            if self.heal_timer > 0:
                draw_text(surface, f"+{self.healed} Leben", fonts.menu, (110, 220, 130),
                          outline=1.5, midbottom=(settings.SCREEN_WIDTH // 2, 180))
            if bosses:
                label = bosses[0].title or bosses[0].stats.name
                kind = "BOSS" if bosses[0].rank == "boss" else "MINI-BOSS"
                color = tuple(int(c * (0.7 + 0.3 * pulse)) for c in KO_COLOR)
                draw_center_text(surface, f"{kind}: {label.upper()}", fonts.menu,
                                 color, 258)  # type: ignore[arg-type]

    def _draw_pause(self, surface: pygame.Surface) -> None:
        fonts = self.app.fonts
        dim_surface(surface)
        panel = pygame.Rect(0, 0, 340, 250)
        panel.center = (settings.SCREEN_WIDTH // 2 - 200, settings.SCREEN_HEIGHT // 2)
        combos = pygame.Rect(panel.right + 20, 0, 380, 270)
        combos.centery = panel.centery
        draw_combo_list(surface, fonts, combos)
        draw_panel(surface, panel, accent=GOLD)
        draw_text(surface, "PAUSE", fonts.large, GOLD, outline=2,
                  midtop=(panel.centerx, panel.top + 8))
        self.pause_menu.draw(surface, fonts.medium, panel.top + 96, spacing=44,
                             x=panel.centerx)
