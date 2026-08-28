import pytest

from dxball.core import constants as C
from dxball.core.entities import (
    BRICK_POINTS,
    CHAR_TO_KIND,
    INSTANT_POWERUPS,
    OPPOSITE,
    TIMED_POWERUPS,
    Ball,
    Brick,
    BrickKind,
    Capsule,
    Paddle,
    PowerUpKind,
    silver_hits_for_level,
)
from dxball.core.vector import Vec2


def test_every_level_char_maps_to_a_kind():
    assert set(CHAR_TO_KIND) == set("ROYGBPSX#")


def test_every_kind_has_a_point_value():
    assert set(BRICK_POINTS) == set(BrickKind)


def test_gold_is_worth_nothing_and_indestructible():
    assert BRICK_POINTS[BrickKind.GOLD] == 0
    assert Brick(col=0, row=0, kind=BrickKind.GOLD, hits_left=1).is_indestructible


def test_brick_aabb_is_left_top_right_bottom_and_sits_in_its_cell():
    brick = Brick(col=2, row=3, kind=BrickKind.RED, hits_left=1)
    left, top, right, bottom = brick.aabb()
    assert left < right and top < bottom
    assert right - left == pytest.approx(C.BRICK_W)
    assert bottom - top == pytest.approx(C.BRICK_H)
    # Centred in cell (2, 3).
    cell_cx = C.FIELD_ORIGIN_X + 2 * C.CELL_W + C.CELL_W / 2
    assert (left + right) / 2 == pytest.approx(cell_cx)


def test_paddle_aabb_is_centred_on_center_x():
    paddle = Paddle(center_x=400.0, width=C.PADDLE_W_NORMAL)
    left, top, right, bottom = paddle.aabb()
    assert (left + right) / 2 == pytest.approx(400.0)
    assert right - left == pytest.approx(C.PADDLE_W_NORMAL)
    assert bottom - top == pytest.approx(C.PADDLE_H)


def test_capsule_aabb_dimensions():
    left, top, right, bottom = Capsule(pos=Vec2(100.0, 200.0),
                                       kind=PowerUpKind.EXPAND).aabb()
    assert right - left == pytest.approx(C.CAPSULE_W)
    assert bottom - top == pytest.approx(C.CAPSULE_H)


def test_silver_gets_an_extra_hit_from_the_threshold_level():
    assert silver_hits_for_level(1) == C.SILVER_HITS
    assert silver_hits_for_level(C.SILVER_HARD_FROM_LEVEL - 1) == C.SILVER_HITS
    assert silver_hits_for_level(C.SILVER_HARD_FROM_LEVEL) == C.SILVER_HITS_HARD
    assert silver_hits_for_level(99) == C.SILVER_HITS_HARD


def test_opposites_are_symmetric():
    """Cancellation logic reads this table from both directions."""
    for a, b in OPPOSITE.items():
        assert OPPOSITE[b] is a


def test_timed_and_instant_powerups_partition_the_enum():
    assert TIMED_POWERUPS.isdisjoint(INSTANT_POWERUPS)
    assert TIMED_POWERUPS | INSTANT_POWERUPS == set(PowerUpKind)


def test_ball_defaults_to_free_flight():
    ball = Ball(pos=Vec2(0.0, 0.0), vel=Vec2(0.0, -1.0))
    assert ball.stuck is False
    assert ball.radius == pytest.approx(C.BALL_RADIUS)
