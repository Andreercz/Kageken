"""Fighter entity: state machine, physics and attacks.

The logic in :meth:`Fighter.update` does not touch the display, so it can be
unit-tested headless. :meth:`Fighter.draw` delegates to the procedural
renderer in :mod:`src.game.graphics` and can be swapped for sprites.

The game runs at a fixed logic rate of ``settings.FPS``; every call to
:meth:`Fighter.update` is exactly one logic frame.
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

import pygame

from src.controllers.base import NO_INPUT, FighterInput
from src.game import gfx, settings
from src.game.attacks import (
    AIR_KICK,
    BASIC_ATTACKS,
    GETUP_FRAMES,
    SWEEP,
    AttackData,
    AttackType,
    combo_follow_up,
)
from src.game.characters import CharacterStats
from src.game.projectile import Projectile

if TYPE_CHECKING:
    from src.game.graphics.fighter_renderer import FighterRenderer

CROUCH_HEIGHT_FACTOR = 0.6
BACKWARD_SPEED_FACTOR = 0.75
STUN_FRICTION = 0.85          # per-frame multiplier on knockback velocity
HIT_FLASH_FRAMES = 6
BUFFER_FRAMES = 12            # a button pressed during an attack is remembered this long
KNOCKDOWN_LIFT = 420.0        # upward speed when thrown to the floor (px/s)


class FighterState(str, Enum):
    """High-level state of a fighter."""

    IDLE = "idle"
    WALK = "walk"
    CROUCH = "crouch"
    JUMP = "jump"
    ATTACK = "attack"
    HITSTUN = "hitstun"
    BLOCKSTUN = "blockstun"
    KO = "ko"


class Fighter:
    """A single combatant on the stage.

    Position convention: ``x`` is the horizontal centre, ``y`` is the feet
    (bottom) of the fighter. ``facing`` is ``1`` for right and ``-1`` for left.
    """

    def __init__(self, stats: CharacterStats, x: float, facing: int = 1) -> None:
        self.stats = stats
        self.start_x = x
        self.start_facing = facing
        self._renderer: FighterRenderer | None = None
        self.reset()

    # ------------------------------------------------------------------ state
    def reset(self) -> None:
        """Put the fighter back to the start position with full HP."""
        self.x = self.start_x
        self.y = float(settings.GROUND_Y)
        self.vx = 0.0
        self.vy = 0.0
        self.facing = self.start_facing
        self.on_ground = True
        self.crouching = False
        self.hp: float = float(self.stats.max_hp)
        self.state = FighterState.IDLE
        self.attack: AttackData | None = None
        self.attack_frame = 0
        self.attack_has_hit = False
        self.stun_frames = 0
        self.special_cooldown = 0.0   # seconds remaining
        self.hit_flash = 0
        self.last_input: FighterInput = NO_INPUT
        self.spawned_projectiles: list[Projectile] = []
        # Combos: buffered button, hits taken in the current combo, knockdown.
        self.buffered: AttackType | None = None
        self.buffer_frames = 0
        self.chain = 0                # follow-ups performed in the current combo
        self.combo_hits = 0           # clean hits taken in a row (while in hitstun)
        self.last_hit_by = ""         # name of the attack that hit this fighter last
        self.last_hit_high = True     # head hit (True) or body/leg hit
        self.knocked_down = False
        self.victorious = False       # set by the scene: plays the victory pose
        # Purely visual animation clocks (do not influence game logic).
        self.anim_time = 0.0
        self.walk_distance = 0.0

    @property
    def max_hp(self) -> int:
        return self.stats.max_hp

    @property
    def is_ko(self) -> bool:
        return self.state == FighterState.KO

    @property
    def is_attacking(self) -> bool:
        return self.state == FighterState.ATTACK

    @property
    def is_stunned(self) -> bool:
        return self.state in (FighterState.HITSTUN, FighterState.BLOCKSTUN)

    @property
    def can_act(self) -> bool:
        """True if the fighter accepts new commands this frame."""
        return not (self.is_attacking or self.is_stunned or self.is_ko)

    @property
    def invulnerable(self) -> bool:
        """Fighters on the floor (knockdown) cannot be hit."""
        return self.knocked_down

    @property
    def getting_up(self) -> bool:
        """True during the last frames of a knockdown (standing up)."""
        return self.knocked_down and self.on_ground and self.stun_frames <= GETUP_FRAMES

    @property
    def special_ready(self) -> bool:
        return self.special_cooldown <= 0.0

    @property
    def height(self) -> int:
        """Current body height (smaller while crouching)."""
        if self.crouching:
            return int(self.stats.height * CROUCH_HEIGHT_FACTOR)
        return self.stats.height

    @property
    def rect(self) -> pygame.Rect:
        """Hurtbox of the fighter in screen coordinates."""
        w = self.stats.width
        h = self.height
        return pygame.Rect(int(self.x - w / 2), int(self.y - h), w, h)

    @property
    def attack_active(self) -> bool:
        """True while the current attack's hitbox is out."""
        if self.attack is None:
            return False
        a = self.attack
        return a.startup <= self.attack_frame < a.startup + a.active

    def hitbox(self) -> pygame.Rect | None:
        """Return the active attack hitbox, or ``None`` if there is none."""
        if not self.attack_active or self.attack is None:
            return None
        if self.attack.projectile is not None:
            return None  # the projectile carries the hitbox
        return self.attack_rect(self.attack)

    def attack_rect(self, attack: AttackData) -> pygame.Rect:
        """Geometry of ``attack`` relative to the current body position."""
        body = self.rect
        half_w = body.width // 2
        cy = body.top + int(body.height * attack.hit_y)
        if self.facing > 0:
            left = body.centerx
        else:
            left = body.centerx - half_w - attack.reach
        rect = pygame.Rect(left, 0, half_w + attack.reach, attack.hit_height)
        rect.centery = cy
        return rect

    def is_holding_away_from(self, other_x: float) -> bool:
        """True if the last input points away from position ``other_x``."""
        if other_x >= self.x:
            return self.last_input.left and not self.last_input.right
        return self.last_input.right and not self.last_input.left

    def can_block_against(self, attacker_x: float) -> bool:
        """True if the fighter would block an attack coming from ``attacker_x``."""
        if not self.on_ground or self.is_ko:
            return False
        if self.state in (FighterState.ATTACK, FighterState.HITSTUN):
            return False
        return self.is_holding_away_from(attacker_x)

    def face_towards(self, other_x: float) -> None:
        """Turn towards the opponent (only when free and on the ground)."""
        if self.on_ground and self.can_act and abs(other_x - self.x) > 2:
            self.facing = 1 if other_x > self.x else -1

    # --------------------------------------------------------------- reaction
    def take_hit(
        self, damage: float, stun: int, knockback_dir: int,
        knockback: float, blocked: bool, knockdown: bool = False,
    ) -> None:
        """Apply damage and stun from an attack.

        Consecutive clean hits while still in hitstun count as a combo
        (``combo_hits``). A clean ``knockdown`` hit throws the fighter to the
        floor.
        """
        if not blocked:
            self.combo_hits = self.combo_hits + 1 if self.state == FighterState.HITSTUN else 1
        self.hp = max(0.0, self.hp - damage)
        self.attack = None
        self.buffered = None
        self.crouching = self.crouching and blocked
        self.hit_flash = HIT_FLASH_FRAMES
        if self.hp <= 0:
            self.state = FighterState.KO
            self.vx = knockback_dir * knockback * 0.8
            self.vy = -500.0
            self.on_ground = False
            return
        self.state = FighterState.BLOCKSTUN if blocked else FighterState.HITSTUN
        self.stun_frames = stun
        self.vx = knockback_dir * knockback * (0.5 if blocked else 1.0)
        if knockdown and not blocked:
            self.knocked_down = True
            self.vx *= 0.6
            self.vy = -KNOCKDOWN_LIFT
            self.on_ground = False

    # ----------------------------------------------------------------- update
    def update(self, inp: FighterInput, dt: float) -> None:
        """Advance the fighter by one logic frame using controller ``inp``."""
        self.last_input = inp
        self.special_cooldown = max(0.0, self.special_cooldown - dt)
        self.hit_flash = max(0, self.hit_flash - 1)
        self.anim_time += dt
        if self.on_ground:
            self.walk_distance += abs(self.vx) * dt

        if self.is_ko:
            self.vx *= 0.97 if not self.on_ground else STUN_FRICTION
        elif self.is_stunned:
            self._update_stun()
        elif self.is_attacking:
            self._update_attack()
        else:
            self._handle_free_input(inp)

        self._apply_physics(dt)

    def _update_stun(self) -> None:
        if self.knocked_down and not self.on_ground:
            self.vx *= 0.98             # flying backwards; the floor time starts on landing
            return
        self.vx *= STUN_FRICTION
        self.stun_frames -= 1
        if self.stun_frames <= 0:
            self.state = FighterState.IDLE if self.on_ground else FighterState.JUMP
            self.knocked_down = False
            self.combo_hits = 0

    def _update_attack(self) -> None:
        self._buffer(self.last_input)
        if self._try_chain():
            return
        attack = self.attack
        assert attack is not None
        self.attack_frame += 1
        if self.attack_frame == attack.startup:
            self._on_attack_active(attack)
        if self.on_ground:
            if self.attack_frame < attack.startup + attack.active:
                self.vx = self.facing * attack.lunge
            else:
                self.vx = 0.0
        if self.attack_frame >= attack.total_frames:
            self.attack = None
            self.chain = 0
            self.state = FighterState.IDLE if self.on_ground else FighterState.JUMP

    # ----------------------------------------------------------------- combos
    def _buffer(self, inp: FighterInput) -> None:
        """Remember an attack button pressed during an attack."""
        self.buffer_frames -= 1
        pressed = (AttackType.SPECIAL if inp.special else AttackType.HEAVY if inp.heavy
                   else AttackType.KICK if inp.kick else AttackType.LIGHT if inp.light
                   else None)
        if pressed is not None:
            self.buffered, self.buffer_frames = pressed, BUFFER_FRAMES
        elif self.buffer_frames <= 0:
            self.buffered = None

    def _try_chain(self) -> bool:
        """Cancel a connected attack into its combo follow-up.

        The follow-up starts once the hitbox has touched (hit or block) and
        its own active phase is over, so every hit of a combo stays visible.
        """
        attack = self.attack
        if (attack is None or self.buffered is None or not self.attack_has_hit
                or self.attack_frame < attack.startup + attack.active):
            return False
        follow = combo_follow_up(attack, self.buffered, self.stats.special)
        if follow is None or (follow.kind == AttackType.SPECIAL and not self.special_ready):
            return False
        self.buffered = None
        self.chain += 1
        self.crouching = False          # follow-ups are performed standing
        self._start_attack(follow)
        return True

    def _on_attack_active(self, attack: AttackData) -> None:
        """Called once when the attack's active phase begins."""
        if attack.rise > 0:
            self.vy = -attack.rise
            self.on_ground = False
        if attack.projectile is not None:
            body = self.rect
            x = body.centerx + self.facing * (body.width // 2 + attack.projectile.width // 2)
            y = body.top + body.height * attack.hit_y
            self.spawned_projectiles.append(
                Projectile(self, attack, x, y, self.facing)
            )

    def pop_projectiles(self) -> list[Projectile]:
        """Return and clear projectiles spawned since the last call."""
        spawned, self.spawned_projectiles = self.spawned_projectiles, []
        return spawned

    def _handle_free_input(self, inp: FighterInput) -> None:
        if self._try_start_attack(inp):
            return

        self.crouching = self.on_ground and inp.crouch
        direction = int(inp.right) - int(inp.left)

        if not self.on_ground:
            self.state = FighterState.JUMP
            return  # horizontal velocity is kept in the air

        speed = self.stats.walk_speed
        if direction == -self.facing:
            speed *= BACKWARD_SPEED_FACTOR
        if self.crouching:
            self.vx = 0.0
            self.state = FighterState.CROUCH
        else:
            self.vx = direction * speed
            self.state = FighterState.WALK if direction else FighterState.IDLE
            if inp.jump:
                self.vy = -self.stats.jump_power
                self.on_ground = False
                self.state = FighterState.JUMP

    def _try_start_attack(self, inp: FighterInput) -> bool:
        """Start an attack if a button was pressed. Returns True if started."""
        attack: AttackData | None = None
        if inp.special and self.special_ready:
            attack = self.stats.special
        elif inp.heavy:
            attack = BASIC_ATTACKS[AttackType.HEAVY]
        elif inp.kick:
            if not self.on_ground:
                attack = AIR_KICK
            elif inp.crouch:
                attack = SWEEP
            else:
                attack = BASIC_ATTACKS[AttackType.KICK]
        elif inp.light:
            attack = BASIC_ATTACKS[AttackType.LIGHT]
        if attack is None:
            return False
        self.chain = 0
        if attack is SWEEP:
            self.crouching = True
        self._start_attack(attack)
        return True

    def _start_attack(self, attack: AttackData) -> None:
        self.attack = attack
        self.attack_frame = 0
        self.attack_has_hit = False
        self.state = FighterState.ATTACK
        if attack.kind == AttackType.SPECIAL:
            self.special_cooldown = attack.cooldown
        if self.on_ground:
            self.crouching = self.crouching and attack.kind != AttackType.SPECIAL

    def _apply_physics(self, dt: float) -> None:
        if not self.on_ground:
            self.vy += settings.GRAVITY * dt
        self.x += self.vx * dt
        self.y += self.vy * dt

        if self.y >= settings.GROUND_Y:
            self.y = float(settings.GROUND_Y)
            self.vy = 0.0
            if not self.on_ground:
                self.on_ground = True
                if self.state == FighterState.JUMP:
                    self.state = FighterState.IDLE
                    self.vx = 0.0

        self.clamp_to_stage()

    def clamp_to_stage(self) -> None:
        """Keep the fighter inside the visible stage."""
        half_w = self.stats.width / 2
        min_x = settings.STAGE_MARGIN + half_w
        max_x = settings.SCREEN_WIDTH - settings.STAGE_MARGIN - half_w
        self.x = max(min_x, min(max_x, self.x))

    # ------------------------------------------------------------------- draw
    def change_stats(self, stats: CharacterStats) -> None:
        """Swap stats during a fight (boss patterns); HP stays as it is."""
        self.stats = stats
        if self._renderer is not None and self._renderer.stats.name == stats.name:
            self._renderer.stats = stats          # same look: keep animation state

    def draw(self, surface: pygame.Surface, show_boxes: bool = False) -> None:
        """Render the fighter (animated figure, see :mod:`src.game.graphics`)."""
        if (self._renderer is None or self._renderer.stats is not self.stats
                or self._renderer.scale_key != gfx.SCALE):
            from src.game.graphics.fighter_renderer import FighterRenderer

            self._renderer = FighterRenderer(self.stats)
        self._renderer.draw(self, surface)

        if show_boxes:
            gfx.rect(surface, (60, 200, 255), self.rect, 1)
            hb = self.hitbox()
            if hb is not None:
                gfx.rect(surface, (255, 60, 60), hb, 2)
