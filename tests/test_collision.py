import pytest

from dxball.core.collision import sweep_circle_aabb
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
