"""What the simulation reports to whoever is watching.

The core never plays a sound or draws a particle; it says what happened and
the shell decides what that means. This is the whole core/shell seam.
"""

from __future__ import annotations

from dataclasses import dataclass

from dxball.core.entities import BrickKind, PowerUpKind
from dxball.core.vector import Vec2


@dataclass(frozen=True, slots=True)
class BrickHit:
    pos: Vec2
    kind: BrickKind


@dataclass(frozen=True, slots=True)
class BrickDestroyed:
    pos: Vec2
    kind: BrickKind
    points: int


@dataclass(frozen=True, slots=True)
class PaddleBounce:
    pos: Vec2


@dataclass(frozen=True, slots=True)
class WallBounce:
    pos: Vec2


@dataclass(frozen=True, slots=True)
class PowerUpSpawned:
    pos: Vec2
    kind: PowerUpKind


@dataclass(frozen=True, slots=True)
class PowerUpCollected:
    kind: PowerUpKind


@dataclass(frozen=True, slots=True)
class PowerUpExpired:
    kind: PowerUpKind


@dataclass(frozen=True, slots=True)
class LaserFired:
    pos: Vec2


@dataclass(frozen=True, slots=True)
class BallLost:
    pos: Vec2


@dataclass(frozen=True, slots=True)
class LifeLost:
    lives_remaining: int


@dataclass(frozen=True, slots=True)
class ExtraLife:
    lives: int


@dataclass(frozen=True, slots=True)
class LevelComplete:
    level_index: int
    bonus: int


@dataclass(frozen=True, slots=True)
class GameOver:
    score: int


Event = (
    BrickHit
    | BrickDestroyed
    | PaddleBounce
    | WallBounce
    | PowerUpSpawned
    | PowerUpCollected
    | PowerUpExpired
    | LaserFired
    | BallLost
    | LifeLost
    | ExtraLife
    | LevelComplete
    | GameOver
)
