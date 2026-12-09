"""Combat rules: damage calculation, hit detection and body collision."""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from src.game.attacks import AttackData
from src.game.fighter import Fighter, FighterState
from src.game.projectile import Projectile

BLOCK_DAMAGE_FACTOR = 0.2   # blocked attacks deal 20 % (chip damage)
COMBO_SCALING = 0.1         # every combo hit after the second deals 10 % less ...
MIN_COMBO_SCALE = 0.5       # ... but never less than half


def combo_scale(previous_hits: int) -> float:
    """Damage factor for a hit after ``previous_hits`` hits of the same combo."""
    return max(MIN_COMBO_SCALE, 1.0 - COMBO_SCALING * max(0, previous_hits - 1))


def calculate_damage(attack: AttackData, damage_mult: float, blocked: bool,
                     combo_hits: int = 0) -> float:
    """Return the damage an attack deals.

    Args:
        attack: The attack that connected.
        damage_mult: Attacker's character damage multiplier.
        blocked: Whether the defender blocked.
        combo_hits: Clean hits the defender already took in this combo
            (long combos are scaled down, see :func:`combo_scale`).
    """
    damage = attack.damage * damage_mult
    if blocked:
        damage *= BLOCK_DAMAGE_FACTOR
    else:
        damage *= combo_scale(combo_hits)
    return round(damage, 2)


@dataclass(frozen=True)
class HitEvent:
    """Result of an attack (melee or projectile) connecting."""

    attacker: Fighter
    defender: Fighter
    attack: AttackData
    damage: float
    blocked: bool
    position: tuple[int, int]
    direction: int                       # knockback direction (+1 = right)
    projectile: Projectile | None = None


def _make_event(attacker: Fighter, defender: Fighter, attack: AttackData,
                hitbox: pygame.Rect, source_x: float,
                projectile: Projectile | None = None) -> HitEvent | None:
    """Build a hit event if ``hitbox`` overlaps the defender's hurtbox."""
    hurtbox = defender.rect
    if not hitbox.colliderect(hurtbox):
        return None
    blocked = defender.can_block_against(source_x)
    in_combo = defender.state == FighterState.HITSTUN
    damage = calculate_damage(attack, attacker.stats.damage_mult, blocked,
                              defender.combo_hits if in_combo else 0)
    if projectile is not None:
        direction = projectile.direction
    else:
        direction = 1 if defender.x >= attacker.x else -1
    return HitEvent(
        attacker=attacker,
        defender=defender,
        attack=attack,
        damage=damage,
        blocked=blocked,
        position=hitbox.clip(hurtbox).center,
        direction=direction,
        projectile=projectile,
    )


def check_hit(attacker: Fighter, defender: Fighter) -> HitEvent | None:
    """Return a :class:`HitEvent` if the attacker's melee hitbox touches the defender.

    Every attack can hit at most once.
    """
    if (attacker.attack is None or attacker.attack_has_hit or defender.is_ko
            or defender.invulnerable):
        return None
    hitbox = attacker.hitbox()
    if hitbox is None:
        return None
    return _make_event(attacker, defender, attacker.attack, hitbox, attacker.x)


def check_projectile_hit(projectile: Projectile, defender: Fighter) -> HitEvent | None:
    """Return a :class:`HitEvent` if ``projectile`` touches ``defender``."""
    if (not projectile.alive or defender.is_ko or defender.invulnerable
            or projectile.owner is defender):
        return None
    return _make_event(projectile.owner, defender, projectile.attack,
                       projectile.rect, projectile.x, projectile)


def apply_hit(event: HitEvent) -> None:
    """Apply a hit event to the defender and consume the attack/projectile."""
    if event.projectile is not None:
        event.projectile.alive = False
    else:
        event.attacker.attack_has_hit = True
    attack = event.attack
    stun = attack.blockstun if event.blocked else attack.hitstun
    event.defender.take_hit(
        damage=event.damage,
        stun=stun,
        knockback_dir=event.direction,
        knockback=attack.knockback,
        blocked=event.blocked,
        knockdown=attack.knockdown,
    )
    if not event.blocked:
        event.defender.last_hit_by = attack.name
        event.defender.last_hit_high = attack.hit_y < 0.45


def clash_projectiles(projectiles: list[Projectile]) -> None:
    """Opposing projectiles that touch cancel each other out."""
    for i, a in enumerate(projectiles):
        for b in projectiles[i + 1:]:
            if (a.alive and b.alive and a.owner is not b.owner
                    and a.rect.colliderect(b.rect)):
                a.alive = b.alive = False


def resolve_combat(f1: Fighter, f2: Fighter,
                   projectiles: list[Projectile] | None = None) -> list[HitEvent]:
    """Check all attacks of both fighters simultaneously (trades are possible)."""
    projectiles = projectiles or []
    clash_projectiles(projectiles)
    candidates = [check_hit(f1, f2), check_hit(f2, f1)]
    for projectile in projectiles:
        target = f2 if projectile.owner is f1 else f1
        candidates.append(check_projectile_hit(projectile, target))
    events = [e for e in candidates if e is not None]
    for event in events:
        apply_hit(event)
    return events


def separate_fighters(f1: Fighter, f2: Fighter) -> None:
    """Push overlapping fighters apart so they cannot walk through each other."""
    if f1.is_ko or f2.is_ko:
        return
    r1, r2 = f1.rect, f2.rect
    if not r1.colliderect(r2):
        return
    overlap = min(r1.right, r2.right) - max(r1.left, r2.left)
    if overlap <= 0:
        return
    push = overlap / 2 + 0.5
    if f1.x <= f2.x:
        f1.x -= push
        f2.x += push
    else:
        f1.x += push
        f2.x -= push
    f1.clamp_to_stage()
    f2.clamp_to_stage()
    # If one fighter is pinned at the wall, push the other one instead.
    r1, r2 = f1.rect, f2.rect
    if r1.colliderect(r2):
        rest = min(r1.right, r2.right) - max(r1.left, r2.left)
        if f1.x <= f2.x:
            f2.x += rest
        else:
            f1.x += rest
        f1.clamp_to_stage()
        f2.clamp_to_stage()
