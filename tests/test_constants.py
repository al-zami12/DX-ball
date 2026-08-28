from dxball.core import constants as C


def test_brick_grid_exactly_fills_playfield():
    assert C.GRID_COLS * C.CELL_W == C.PLAYFIELD_R - C.PLAYFIELD_L


def test_brick_fits_inside_its_cell():
    assert C.BRICK_W < C.CELL_W
    assert C.BRICK_H < C.CELL_H


def test_brick_field_starts_below_hud():
    assert C.FIELD_ORIGIN_Y >= C.PLAYFIELD_T
    assert C.FIELD_ORIGIN_X == C.PLAYFIELD_L


def test_grid_cannot_overflow_the_playfield_vertically():
    field_bottom = C.FIELD_ORIGIN_Y + C.GRID_ROWS_MAX * C.CELL_H
    assert field_bottom < C.PADDLE_Y


def test_widest_paddle_fits_in_playfield():
    assert C.PADDLE_W_WIDE < C.PLAYFIELD_R - C.PLAYFIELD_L


def test_paddle_widths_are_ordered():
    assert C.PADDLE_W_NARROW < C.PADDLE_W_NORMAL < C.PADDLE_W_WIDE


def test_fastest_reachable_ball_cannot_tunnel_a_brick():
    """Spec 3.2 asserts brick-body tunneling is unreachable at the shipped
    physics rate. That claim is arithmetic on these constants, so pin it."""
    fastest = C.BALL_BASE_SPEED * C.LEVEL_SPEED_MAX * C.FAST_FACTOR
    px_per_step = fastest * C.PHYSICS_DT
    assert px_per_step < C.BRICK_H


def test_max_bounce_angle_never_produces_a_shallow_ball():
    """A paddle bounce must never itself trip the shallow-angle guard."""
    import math
    vertical_fraction = math.cos(math.radians(C.MAX_BOUNCE_ANGLE_DEG))
    assert vertical_fraction > C.MIN_VERTICAL_FRACTION


def test_silver_gets_harder_not_easier():
    assert C.SILVER_HITS_HARD > C.SILVER_HITS
