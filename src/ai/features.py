"""Game-state features ("observations") seen from one fighter's perspective.

The same features are used by
    * the rule-based AI (step 5),
    * the data logger that writes the training CSV (step 6),
    * the trained model that predicts actions (step 7).

They only contain information a human player can also see on screen.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

from src.game import settings

if TYPE_CHECKING:
    from src.game.fighter import Fighter
    from src.game.projectile import Projectile

NO_PROJECTILE_DISTANCE = float(settings.SCREEN_WIDTH)


@dataclass(frozen=True)
class Observation:
    """Snapshot of the fight from the point of view of ``me``.

    Distances are in pixels. ``height_diff`` is positive if the opponent is
    higher (in the air) than me.
    """

    distance: float
    height_diff: float
    own_hp: float
    own_max_hp: float
    opp_hp: float
    opp_max_hp: float
    own_in_air: bool
    opp_in_air: bool
    opp_attacking: bool
    opp_blocking: bool
    opp_stunned: bool
    own_special_cooldown: float
    opp_special_cooldown: float
    projectile_incoming: bool
    projectile_distance: float
    wall_behind: float

    @property
    def own_hp_ratio(self) -> float:
        return self.own_hp / self.own_max_hp if self.own_max_hp else 0.0

    @property
    def opp_hp_ratio(self) -> float:
        return self.opp_hp / self.opp_max_hp if self.opp_max_hp else 0.0

    @property
    def special_ready(self) -> bool:
        return self.own_special_cooldown <= 0.0

    def to_dict(self) -> dict[str, float | bool]:
        return asdict(self)


# Columns the ML model uses (ratios instead of absolute HP so that
# characters with different max HP are comparable).
MODEL_FEATURES: list[str] = [
    "distance",
    "height_diff",
    "own_hp_ratio",
    "opp_hp_ratio",
    "own_in_air",
    "opp_in_air",
    "opp_attacking",
    "opp_blocking",
    "opp_stunned",
    "own_special_cooldown",
    "opp_special_cooldown",
    "projectile_incoming",
    "projectile_distance",
    "wall_behind",
]


def model_feature_vector(obs: Observation) -> list[float]:
    """Return the numeric feature vector in :data:`MODEL_FEATURES` order."""
    values = obs.to_dict()
    values["own_hp_ratio"] = obs.own_hp_ratio
    values["opp_hp_ratio"] = obs.opp_hp_ratio
    return [float(values[name]) for name in MODEL_FEATURES]


def observe(me: Fighter, opponent: Fighter,
            projectiles: Iterable[Projectile] = ()) -> Observation:
    """Build an :class:`Observation` for ``me`` facing ``opponent``."""
    incoming = [
        p for p in projectiles
        if p.alive and p.owner is opponent
        and (me.x - p.x) * p.direction > 0       # flying towards me
    ]
    if incoming:
        proj_dist = min(abs(me.x - p.x) for p in incoming)
    else:
        proj_dist = NO_PROJECTILE_DISTANCE

    # Distance from my back to the wall (small = cornered).
    if opponent.x >= me.x:
        wall_behind = me.rect.left - settings.STAGE_MARGIN
    else:
        wall_behind = settings.SCREEN_WIDTH - settings.STAGE_MARGIN - me.rect.right

    return Observation(
        distance=abs(opponent.x - me.x),
        height_diff=me.y - opponent.y,
        own_hp=me.hp,
        own_max_hp=float(me.max_hp),
        opp_hp=opponent.hp,
        opp_max_hp=float(opponent.max_hp),
        own_in_air=not me.on_ground,
        opp_in_air=not opponent.on_ground,
        opp_attacking=opponent.is_attacking,
        opp_blocking=opponent.can_block_against(me.x),
        opp_stunned=opponent.is_stunned,
        own_special_cooldown=round(me.special_cooldown, 3),
        opp_special_cooldown=round(opponent.special_cooldown, 3),
        projectile_incoming=bool(incoming),
        projectile_distance=float(proj_dist),
        wall_behind=float(max(0, wall_behind)),
    )
