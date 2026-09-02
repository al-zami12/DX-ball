"""Continuous collision detection: circle swept against an axis-aligned box.

See spec section 3.2 for why this is swept rather than overlap-tested.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from dxball.core import constants as C
from dxball.core.constants import EPSILON
from dxball.core.entities import Aabb
from dxball.core.vector import Vec2


@dataclass(frozen=True, slots=True)
class Hit:
    t: float
    """Time of impact, in the same units as `vel` and `max_t` (seconds)."""
    normal: Vec2
    """Unit outward normal of the face struck."""
    point: Vec2
    """Ball CENTRE at the moment of impact (not the surface contact point)."""


def sweep_circle_aabb(
    pos: Vec2,
    vel: Vec2,
    radius: float,
    box: Aabb,
    max_t: float,
) -> Hit | None:
    """Earliest impact of a circle moving along `pos + vel * t`, t in [0, max_t].

    Returns None when there is no impact in that window, when the circle is
    already overlapping the box, or when it is stationary.
    """
    if vel.x == 0.0 and vel.y == 0.0:
        return None

    left, top, right, bottom = box
    # Minkowski expansion: inflate the box, shrink the circle to a point.
    slabs = (
        (pos.x, vel.x, left - radius, right + radius),
        (pos.y, vel.y, top - radius, bottom + radius),
    )

    t_near = -math.inf
    t_far = math.inf
    normal = Vec2(0.0, 0.0)

    for axis, (p, d, lo, hi) in enumerate(slabs):
        if abs(d) < EPSILON:
            # Parallel to this slab: either permanently inside it or never.
            if p < lo or p > hi:
                return None
            continue

        t1 = (lo - p) / d
        t2 = (hi - p) / d
        sign = -1.0  # entering through the low face -> normal points -axis
        if t1 > t2:
            t1, t2 = t2, t1
            sign = 1.0  # entering through the high face -> normal points +axis

        if t1 > t_near:
            t_near = t1
            normal = Vec2(sign, 0.0) if axis == 0 else Vec2(0.0, sign)

        if t2 < t_far:
            t_far = t2

        if t_near > t_far:
            return None

    # t_near < 0 means the circle started inside the expanded box: it is
    # already overlapping. The caller handles that; it is not an impact.
    if t_near < 0.0 or t_near > max_t:
        return None

    return Hit(t=t_near, normal=normal, point=pos + vel * t_near)


def reflect(vel: Vec2, normal: Vec2) -> Vec2:
    """Mirror `vel` about `normal`. Speed is preserved exactly."""
    return vel - normal * (2.0 * vel.dot(normal))


def apply_shallow_angle_guard(vel: Vec2) -> Vec2:
    """Keep the ball from settling into a near-horizontal path (spec 3.4).

    If the vertical component drops below MIN_VERTICAL_FRACTION of total
    speed, raise it to that floor and rebuild the horizontal component so
    total speed is unchanged. Direction signs are preserved.
    """
    speed = vel.length()
    if speed < EPSILON:
        return vel

    min_vy = speed * C.MIN_VERTICAL_FRACTION
    if abs(vel.y) >= min_vy:
        return vel

    y_sign = -1.0 if vel.y <= 0.0 else 1.0
    x_sign = -1.0 if vel.x < 0.0 else 1.0
    new_vy = min_vy * y_sign
    new_vx = math.sqrt(max(speed * speed - new_vy * new_vy, 0.0)) * x_sign
    return Vec2(new_vx, new_vy)


def paddle_bounce_velocity(
    ball_x: float,
    paddle_center_x: float,
    paddle_width: float,
    speed: float,
) -> Vec2:
    """Outgoing velocity for a paddle hit (spec 3.3).

    Where the ball lands sets the angle: centre is vertical, the edges reach
    MAX_BOUNCE_ANGLE_DEG. Always upward, always at exactly `speed`.
    """
    half_width = max(paddle_width / 2.0, EPSILON)
    offset = (ball_x - paddle_center_x) / half_width
    offset = max(-1.0, min(1.0, offset))
    angle = math.radians(C.MAX_BOUNCE_ANGLE_DEG) * offset
    return Vec2(math.sin(angle), -math.cos(angle)) * speed


def launch_velocity(speed: float, drift: int) -> Vec2:
    """Serve velocity (spec 6). `drift` is -1, 0 or +1."""
    if drift == 0:
        return Vec2(0.0, -speed)
    angle = math.radians(C.LAUNCH_ANGLE_DEG) * (1.0 if drift > 0 else -1.0)
    return Vec2(math.sin(angle), -math.cos(angle)) * speed
