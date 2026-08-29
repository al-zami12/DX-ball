"""The things in the playfield. Data plus geometry, no behaviour."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto

from dxball.core import constants as C
from dxball.core.vector import Vec2

Aabb = tuple[float, float, float, float]  # (left, top, right, bottom)


class BrickKind(Enum):
    RED = auto()
    ORANGE = auto()
    YELLOW = auto()
    GREEN = auto()
    BLUE = auto()
    PURPLE = auto()
    SILVER = auto()
    EXPLOSIVE = auto()
    GOLD = auto()


CHAR_TO_KIND: dict[str, BrickKind] = {
    "R": BrickKind.RED,
    "O": BrickKind.ORANGE,
    "Y": BrickKind.YELLOW,
    "G": BrickKind.GREEN,
    "B": BrickKind.BLUE,
    "P": BrickKind.PURPLE,
    "S": BrickKind.SILVER,
    "X": BrickKind.EXPLOSIVE,
    "#": BrickKind.GOLD,
}

BRICK_POINTS: dict[BrickKind, int] = {
    BrickKind.RED: 100,
    BrickKind.ORANGE: 90,
    BrickKind.YELLOW: 80,
    BrickKind.GREEN: 70,
    BrickKind.BLUE: 60,
    BrickKind.PURPLE: 50,
    BrickKind.SILVER: 150,
    BrickKind.EXPLOSIVE: 200,
    BrickKind.GOLD: 0,
}


class PowerUpKind(Enum):
    EXPAND = auto()
    SHRINK = auto()
    SLOW = auto()
    FAST = auto()
    CATCH = auto()
    LASER = auto()
    POWER_BALL = auto()
    MULTI_BALL = auto()
    EXTRA_LIFE = auto()
    POINTS_1000 = auto()
    WARP = auto()
    SKULL = auto()


OPPOSITE: dict[PowerUpKind, PowerUpKind] = {
    PowerUpKind.EXPAND: PowerUpKind.SHRINK,
    PowerUpKind.SHRINK: PowerUpKind.EXPAND,
    PowerUpKind.SLOW: PowerUpKind.FAST,
    PowerUpKind.FAST: PowerUpKind.SLOW,
}

TIMED_POWERUPS: frozenset[PowerUpKind] = frozenset({
    PowerUpKind.EXPAND,
    PowerUpKind.SHRINK,
    PowerUpKind.SLOW,
    PowerUpKind.FAST,
    PowerUpKind.CATCH,
    PowerUpKind.LASER,
    PowerUpKind.POWER_BALL,
})

INSTANT_POWERUPS: frozenset[PowerUpKind] = frozenset({
    PowerUpKind.MULTI_BALL,
    PowerUpKind.EXTRA_LIFE,
    PowerUpKind.POINTS_1000,
    PowerUpKind.WARP,
    PowerUpKind.SKULL,
})

DETRIMENTAL: frozenset[PowerUpKind] = frozenset({
    PowerUpKind.SHRINK,
    PowerUpKind.FAST,
    PowerUpKind.SKULL,
})


def silver_hits_for_level(level_number: int) -> int:
    """Silver bricks toughen from SILVER_HARD_FROM_LEVEL onward (1-based)."""
    if level_number >= C.SILVER_HARD_FROM_LEVEL:
        return C.SILVER_HITS_HARD
    return C.SILVER_HITS


@dataclass(slots=True, eq=False)
class Brick:
    col: int
    row: int
    kind: BrickKind
    hits_left: int
    destroyed: bool = False

    @property
    def is_indestructible(self) -> bool:
        return self.kind is BrickKind.GOLD

    def center(self) -> Vec2:
        return Vec2(
            C.FIELD_ORIGIN_X + self.col * C.CELL_W + C.CELL_W / 2,
            C.FIELD_ORIGIN_Y + self.row * C.CELL_H + C.CELL_H / 2,
        )

    def aabb(self) -> Aabb:
        c = self.center()
        return (
            c.x - C.BRICK_W / 2,
            c.y - C.BRICK_H / 2,
            c.x + C.BRICK_W / 2,
            c.y + C.BRICK_H / 2,
        )


@dataclass(slots=True)
class Ball:
    pos: Vec2
    vel: Vec2
    radius: float = C.BALL_RADIUS
    stuck: bool = False
    stuck_offset: float = 0.0


@dataclass(slots=True)
class Paddle:
    center_x: float
    width: float = C.PADDLE_W_NORMAL
    y: float = C.PADDLE_Y

    def aabb(self) -> Aabb:
        return (
            self.center_x - self.width / 2,
            self.y - C.PADDLE_H / 2,
            self.center_x + self.width / 2,
            self.y + C.PADDLE_H / 2,
        )


@dataclass(slots=True)
class Capsule:
    pos: Vec2
    kind: PowerUpKind

    def aabb(self) -> Aabb:
        return (
            self.pos.x - C.CAPSULE_W / 2,
            self.pos.y - C.CAPSULE_H / 2,
            self.pos.x + C.CAPSULE_W / 2,
            self.pos.y + C.CAPSULE_H / 2,
        )


POWERUP_WEIGHTS: dict[PowerUpKind, float] = {
    PowerUpKind.EXPAND: 12.0,
    PowerUpKind.MULTI_BALL: 11.0,
    PowerUpKind.CATCH: 9.0,
    PowerUpKind.LASER: 9.0,
    PowerUpKind.SLOW: 9.0,
    PowerUpKind.POWER_BALL: 7.0,
    PowerUpKind.POINTS_1000: 8.0,
    PowerUpKind.EXTRA_LIFE: 3.0,
    PowerUpKind.WARP: 2.0,
    PowerUpKind.SHRINK: 9.0,
    PowerUpKind.FAST: 8.0,
    PowerUpKind.SKULL: 5.0,
}


@dataclass(slots=True)
class Laser:
    pos: Vec2

    def aabb(self) -> Aabb:
        return (
            self.pos.x - C.LASER_W / 2,
            self.pos.y - C.LASER_H / 2,
            self.pos.x + C.LASER_W / 2,
            self.pos.y + C.LASER_H / 2,
        )
