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


def test_every_destructible_brick_is_reachable(levels):
    """General enclosure check. The ball can pass through empty cells and
    through cells it has cleared, but never through gold. So a destructible
    brick is reachable exactly when it connects to the outside of the grid
    through non-gold cells. This catches any enclosure shape -- side walls,
    partial-width boxes, pockets -- not just a full-width gold row."""
    from collections import deque

    for level in levels:
        gold = {(b.col, b.row) for b in level.bricks if b.is_indestructible}
        rows = max(b.row for b in level.bricks) + 1

        # Seed only from above the grid and below the last brick row: those
        # are the only cells with genuine physical clearance. FIELD_ORIGIN_X
        # == PLAYFIELD_L and the grid's right edge lands exactly on
        # PLAYFIELD_R (see tests/test_constants.py), so there is zero side
        # clearance next to the grid -- seeding columns -1 / GRID_COLS would
        # assume open space that never physically exists.
        seen: set[tuple[int, int]] = set()
        queue: deque[tuple[int, int]] = deque()
        for row in (-1, rows):
            for col in range(C.GRID_COLS):
                seen.add((col, row))
                queue.append((col, row))

        while queue:
            col, row = queue.popleft()
            for dcol, drow in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nxt = (col + dcol, row + drow)
                if not (0 <= nxt[0] < C.GRID_COLS and -1 <= nxt[1] <= rows):
                    continue
                if nxt in seen or nxt in gold:
                    continue
                seen.add(nxt)
                queue.append(nxt)

        stranded = [
            b for b in level.bricks
            if not b.is_indestructible and (b.col, b.row) not in seen
        ]
        assert not stranded, (
            f"{level.name}: {len(stranded)} destructible brick(s) sealed behind "
            f"gold and unreachable, e.g. col={stranded[0].col} row={stranded[0].row}"
        )


def test_later_levels_are_not_trivially_small(levels):
    for level in levels[6:]:
        assert level.destructible_count() >= 20
