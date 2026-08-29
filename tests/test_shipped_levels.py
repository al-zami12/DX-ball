from pathlib import Path

import pytest

from dxball.core import constants as C
from dxball.core.level import Level, load_all_levels

LEVEL_DIR = Path(__file__).resolve().parent.parent / "dxball" / "levels"


@pytest.fixture(scope="module")
def levels() -> list[Level]:
    return load_all_levels(LEVEL_DIR)


def test_twelve_levels_ship(levels):
    assert len(levels) == 12


def test_every_level_parses_and_is_clearable(levels):
    """load_all_levels already raises on unclearable levels; this states the
    guarantee explicitly so the reason it matters stays visible."""
    for level in levels:
        assert level.destructible_count() > 0


def test_every_level_has_a_distinct_name(levels):
    names = [level.name for level in levels]
    assert len(set(names)) == len(names)
    assert all(name.strip() for name in names)


def test_speeds_stay_within_the_designed_range(levels):
    for level in levels:
        assert C.LEVEL_SPEED_MIN <= level.speed <= C.LEVEL_SPEED_MAX


def test_difficulty_ramps_monotonically(levels):
    speeds = [level.speed for level in levels]
    assert speeds == sorted(speeds)
    assert speeds[0] == pytest.approx(C.LEVEL_SPEED_MIN)
    assert speeds[-1] == pytest.approx(C.LEVEL_SPEED_MAX)


def test_no_brick_sits_outside_the_grid(levels):
    for level in levels:
        for brick in level.bricks:
            assert 0 <= brick.col < C.GRID_COLS
            assert 0 <= brick.row < C.GRID_ROWS_MAX


def test_gold_bricks_never_seal_off_the_playfield(levels):
    """A full-width gold row with destructible bricks above it makes those
    bricks unreachable, which is unclearable in a way the parser's
    destructible-count check cannot see."""
    for level in levels:
        gold_rows = {
            row
            for row in range(C.GRID_ROWS_MAX)
            if sum(1 for b in level.bricks
                   if b.row == row and b.is_indestructible) == C.GRID_COLS
        }
        for brick in level.bricks:
            if brick.is_indestructible:
                continue
            assert not any(brick.row < gold_row for gold_row in gold_rows), (
                f"{level.name}: destructible brick at row {brick.row} is sealed "
                f"behind a full gold row"
            )


def test_later_levels_are_not_trivially_small(levels):
    for level in levels[6:]:
        assert level.destructible_count() >= 20
