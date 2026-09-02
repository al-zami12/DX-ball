import math

import pytest

from dxball.core import constants as C
from dxball.core.collision import (
    apply_shallow_angle_guard,
    launch_velocity,
    paddle_bounce_velocity,
    reflect,
    sweep_circle_aabb,
)
from dxball.core.vector import Vec2

BOX = (100.0, 100.0, 200.0, 150.0)  # left, top, right, bottom


def test_head_on_hit_from_below_reports_downward_normal():
    hit = sweep_circle_aabb(
        pos=Vec2(150.0, 300.0), vel=Vec2(0.0, -1000.0),
        radius=10.0, box=BOX, max_t=1.0,
    )
    assert hit is not None
    assert hit.normal == Vec2(0.0, 1.0)
    # Impact when the ball centre reaches bottom + radius = 160.
    assert hit.point.y == pytest.approx(160.0)
    assert hit.t == pytest.approx((300.0 - 160.0) / 1000.0)


def test_hit_from_the_left_reports_leftward_normal():
    hit = sweep_circle_aabb(
        pos=Vec2(0.0, 125.0), vel=Vec2(1000.0, 0.0),
        radius=10.0, box=BOX, max_t=1.0,
    )
    assert hit is not None
    assert hit.normal == Vec2(-1.0, 0.0)
    assert hit.point.x == pytest.approx(90.0)


def test_motion_that_stops_short_is_not_a_hit():
    """max_t bounds the query; a hit beyond it belongs to a later step."""
    hit = sweep_circle_aabb(
        pos=Vec2(150.0, 300.0), vel=Vec2(0.0, -100.0),
        radius=10.0, box=BOX, max_t=0.5,
    )
    assert hit is None


def test_motion_parallel_to_the_box_never_hits():
    hit = sweep_circle_aabb(
        pos=Vec2(150.0, 300.0), vel=Vec2(1000.0, 0.0),
        radius=10.0, box=BOX, max_t=1.0,
    )
    assert hit is None


def test_motion_away_from_the_box_never_hits():
    hit = sweep_circle_aabb(
        pos=Vec2(150.0, 300.0), vel=Vec2(0.0, 1000.0),
        radius=10.0, box=BOX, max_t=1.0,
    )
    assert hit is None


def test_a_ball_already_overlapping_reports_no_hit():
    """Overlap is a recovery case for the caller, not a collision. Reporting
    a hit here would reflect the ball every step and trap it inside."""
    hit = sweep_circle_aabb(
        pos=Vec2(150.0, 125.0), vel=Vec2(0.0, -1000.0),
        radius=10.0, box=BOX, max_t=1.0,
    )
    assert hit is None


def test_zero_velocity_reports_no_hit():
    hit = sweep_circle_aabb(
        pos=Vec2(150.0, 300.0), vel=Vec2(0.0, 0.0),
        radius=10.0, box=BOX, max_t=1.0,
    )
    assert hit is None


def test_extreme_speed_still_registers_the_hit():
    """The property the whole swept approach exists to guarantee: no speed
    is fast enough to pass through a box unnoticed."""
    hit = sweep_circle_aabb(
        pos=Vec2(150.0, 1_000_000.0), vel=Vec2(0.0, -1_000_000_000.0),
        radius=7.0, box=BOX, max_t=1.0,
    )
    assert hit is not None
    assert hit.normal == Vec2(0.0, 1.0)


def test_diagonal_hit_picks_the_face_actually_reached_first():
    # Starts left of and below the box, moving up-and-right at 45 degrees.
    # It reaches the left face before the bottom face, so the normal is -x.
    hit = sweep_circle_aabb(
        pos=Vec2(50.0, 155.0), vel=Vec2(200.0, -200.0),
        radius=5.0, box=BOX, max_t=10.0,
    )
    assert hit is not None
    assert hit.normal.x == pytest.approx(-1.0)


def test_hit_time_is_within_the_queried_window():
    hit = sweep_circle_aabb(
        pos=Vec2(150.0, 300.0), vel=Vec2(0.0, -1000.0),
        radius=10.0, box=BOX, max_t=1.0,
    )
    assert hit is not None
    assert 0.0 <= hit.t <= 1.0


def test_reflect_off_a_horizontal_surface_flips_only_y():
    assert reflect(Vec2(3.0, -4.0), Vec2(0.0, 1.0)) == Vec2(3.0, 4.0)


def test_reflect_off_a_vertical_surface_flips_only_x():
    assert reflect(Vec2(3.0, -4.0), Vec2(-1.0, 0.0)) == Vec2(-3.0, -4.0)


def test_reflection_preserves_speed():
    v = reflect(Vec2(3.0, -4.0), Vec2(0.0, 1.0))
    assert v.length() == pytest.approx(5.0)


def test_shallow_guard_leaves_a_healthy_angle_alone():
    v = Vec2(3.0, -4.0)
    assert apply_shallow_angle_guard(v) == v


def test_shallow_guard_lifts_a_near_horizontal_ball():
    speed = 400.0
    v = Vec2(speed * 0.999, -speed * 0.01).with_speed(speed)
    out = apply_shallow_angle_guard(v)
    assert abs(out.y) / out.length() >= C.MIN_VERTICAL_FRACTION - 1e-6


def test_shallow_guard_preserves_speed_exactly():
    speed = 400.0
    v = Vec2(speed, -1.0).with_speed(speed)
    assert apply_shallow_angle_guard(v).length() == pytest.approx(speed)


def test_shallow_guard_preserves_travel_direction_signs():
    """Lifting the angle must not send the ball back the way it came."""
    out = apply_shallow_angle_guard(Vec2(-400.0, 1.0))
    assert out.x < 0.0
    assert out.y > 0.0


def test_shallow_guard_ignores_a_stationary_ball():
    assert apply_shallow_angle_guard(Vec2(0.0, 0.0)) == Vec2(0.0, 0.0)


def test_paddle_centre_hit_goes_nearly_straight_up():
    v = paddle_bounce_velocity(400.0, 400.0, C.PADDLE_W_NORMAL, 420.0)
    assert v.x == pytest.approx(0.0, abs=1e-9)
    assert v.y == pytest.approx(-420.0)


def test_paddle_edge_hit_kicks_out_to_the_maximum_angle():
    half = C.PADDLE_W_NORMAL / 2
    v = paddle_bounce_velocity(400.0 + half, 400.0, C.PADDLE_W_NORMAL, 420.0)
    angle = math.degrees(math.atan2(v.x, -v.y))
    assert angle == pytest.approx(C.MAX_BOUNCE_ANGLE_DEG)


def test_paddle_bounce_is_symmetric_about_the_centre():
    half = C.PADDLE_W_NORMAL / 2
    left = paddle_bounce_velocity(400.0 - half / 2, 400.0, C.PADDLE_W_NORMAL, 420.0)
    right = paddle_bounce_velocity(400.0 + half / 2, 400.0, C.PADDLE_W_NORMAL, 420.0)
    assert left.x == pytest.approx(-right.x)
    assert left.y == pytest.approx(right.y)


def test_paddle_bounce_always_sends_the_ball_upward():
    for offset in (-200.0, -50.0, 0.0, 50.0, 200.0):
        v = paddle_bounce_velocity(400.0 + offset, 400.0, C.PADDLE_W_NORMAL, 420.0)
        assert v.y < 0.0


def test_paddle_bounce_beyond_the_edge_is_clamped_not_extrapolated():
    """A hit registered slightly outside the paddle must not exceed the
    maximum angle, or the ball can leave nearly horizontally."""
    v = paddle_bounce_velocity(400.0 + 500.0, 400.0, C.PADDLE_W_NORMAL, 420.0)
    angle = math.degrees(math.atan2(v.x, -v.y))
    assert angle == pytest.approx(C.MAX_BOUNCE_ANGLE_DEG)


def test_paddle_bounce_preserves_speed():
    v = paddle_bounce_velocity(430.0, 400.0, C.PADDLE_W_NORMAL, 420.0)
    assert v.length() == pytest.approx(420.0)


def test_launch_goes_up_and_drifts_toward_the_given_side():
    assert launch_velocity(420.0, 0).x == pytest.approx(0.0, abs=1e-9)
    assert launch_velocity(420.0, 1).x > 0.0
    assert launch_velocity(420.0, -1).x < 0.0
    for drift in (-1, 0, 1):
        v = launch_velocity(420.0, drift)
        assert v.y < 0.0
        assert v.length() == pytest.approx(420.0)


def test_diagonal_hit_where_the_y_face_wins():
    """Companion to the x-face diagonal test. Without this, a sign error
    confined to the contested-y branch passes every other test."""
    hit = sweep_circle_aabb(
        pos=Vec2(50.0, 230.0), vel=Vec2(100.0, -100.0),
        radius=10.0, box=BOX, max_t=10.0,
    )
    assert hit is not None
    assert hit.normal == Vec2(0.0, 1.0)
    assert hit.point.x == pytest.approx(120.0)
    assert hit.point.y == pytest.approx(160.0)


def test_a_hit_landing_exactly_on_max_t_is_accepted():
    """Boundary: the guard is `t_near > max_t`, so t == max_t is a hit.
    Rejecting it would leave the ball tangent at the next step's start."""
    hit = sweep_circle_aabb(
        pos=Vec2(150.0, 300.0), vel=Vec2(0.0, -280.0),
        radius=10.0, box=BOX, max_t=0.5,
    )
    assert hit is not None
    assert hit.t == pytest.approx(0.5)
