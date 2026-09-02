import math

import pytest

from dxball.core.vector import ZERO, Vec2


def test_addition_and_subtraction():
    assert Vec2(1.0, 2.0) + Vec2(3.0, 4.0) == Vec2(4.0, 6.0)
    assert Vec2(3.0, 4.0) - Vec2(1.0, 2.0) == Vec2(2.0, 2.0)


def test_scalar_multiplication_both_ways():
    assert Vec2(1.0, -2.0) * 3.0 == Vec2(3.0, -6.0)
    assert 3.0 * Vec2(1.0, -2.0) == Vec2(3.0, -6.0)


def test_negation():
    assert -Vec2(1.0, -2.0) == Vec2(-1.0, 2.0)


def test_length_and_length_squared():
    assert Vec2(3.0, 4.0).length() == pytest.approx(5.0)
    assert Vec2(3.0, 4.0).length_squared() == pytest.approx(25.0)


def test_normalized_has_unit_length():
    assert Vec2(3.0, 4.0).normalized().length() == pytest.approx(1.0)


def test_normalizing_zero_returns_zero_rather_than_raising():
    """Called on every step; a raise here would crash the game on a
    stationary ball, so it must degrade quietly."""
    assert ZERO.normalized() == ZERO


def test_dot_product():
    assert Vec2(1.0, 2.0).dot(Vec2(3.0, 4.0)) == pytest.approx(11.0)
    assert Vec2(1.0, 0.0).dot(Vec2(0.0, 1.0)) == pytest.approx(0.0)


def test_with_speed_sets_magnitude_and_keeps_direction():
    v = Vec2(3.0, 4.0).with_speed(10.0)
    assert v.length() == pytest.approx(10.0)
    assert math.isclose(v.x / v.y, 3.0 / 4.0)


def test_vec2_is_immutable():
    with pytest.raises(AttributeError):
        Vec2(1.0, 1.0).x = 5.0  # type: ignore[misc]
