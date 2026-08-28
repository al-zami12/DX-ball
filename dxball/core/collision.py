"""Continuous collision detection: circle swept against an axis-aligned box.

See spec section 3.2 for why this is swept rather than overlap-tested.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from dxball.core.constants import EPSILON
from dxball.core.entities import Aabb
from dxball.core.vector import Vec2


@dataclass(frozen=True, slots=True)
class Hit:
    t: float
    """Fraction of the queried motion consumed before impact."""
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
