import pytest

from dxball.core import constants as C
from dxball.core.entities import BrickKind
from dxball.core.level import Level, LevelParseError, parse_level

GOOD = """\
# name: Opening Salvo
# speed: 1.0
# a plain comment line, ignored
.............
..RRRRRRRRR..
..OOOOOOOOO..
"""


def test_parses_headers():
    level = parse_level(GOOD)
    assert level.name == "Opening Salvo"
    assert level.speed == pytest.approx(1.0)


def test_skips_empty_cells_and_keeps_the_rest():
    level = parse_level(GOOD)
    assert len(level.bricks) == 18
    assert {b.kind for b in level.bricks} == {BrickKind.RED, BrickKind.ORANGE}


def test_grid_coordinates_are_zero_based_and_row_major():
    level = parse_level(GOOD)
    reds = [b for b in level.bricks if b.kind is BrickKind.RED]
    assert all(b.row == 1 for b in reds)
    assert sorted(b.col for b in reds) == list(range(2, 11))


def test_single_hit_bricks_start_with_one_hit():
    level = parse_level(GOOD)
    assert all(b.hits_left == 1 for b in level.bricks)


def test_silver_hit_count_follows_the_level_number():
    text = "# name: S\n# speed: 1.0\n..SSS........\n"
    assert parse_level(text, level_number=1).bricks[0].hits_left == C.SILVER_HITS
    assert (parse_level(text, level_number=C.SILVER_HARD_FROM_LEVEL)
            .bricks[0].hits_left == C.SILVER_HITS_HARD)


def test_gold_is_not_counted_as_destructible():
    text = "# name: G\n# speed: 1.0\n#####RR######\n"
    level = parse_level(text)
    assert level.destructible_count() == 2


def test_unknown_character_is_rejected_with_file_and_line():
    text = "# name: Bad\n# speed: 1.0\n..RRR?RRR....\n"
    with pytest.raises(LevelParseError) as exc:
        parse_level(text, source="bad.lvl")
    assert "bad.lvl" in str(exc.value)
    assert "line 3" in str(exc.value)
    assert "?" in str(exc.value)


def test_ragged_row_is_rejected():
    text = "# name: Bad\n# speed: 1.0\n..RRR\n.............\n"
    with pytest.raises(LevelParseError) as exc:
        parse_level(text, source="ragged.lvl")
    assert "line 3" in str(exc.value)


def test_too_many_rows_is_rejected():
    rows = "\n".join(["....R........"] * (C.GRID_ROWS_MAX + 1))
    with pytest.raises(LevelParseError):
        parse_level(f"# name: Tall\n# speed: 1.0\n{rows}\n")


def test_missing_name_header_is_rejected():
    with pytest.raises(LevelParseError) as exc:
        parse_level("# speed: 1.0\n....R........\n")
    assert "name" in str(exc.value)


def test_missing_speed_header_is_rejected():
    with pytest.raises(LevelParseError) as exc:
        parse_level("# name: N\n....R........\n")
    assert "speed" in str(exc.value)


def test_non_numeric_speed_is_rejected():
    with pytest.raises(LevelParseError) as exc:
        parse_level("# name: N\n# speed: quick\n....R........\n")
    assert "speed" in str(exc.value)


def test_level_with_no_destructible_bricks_is_rejected():
    """The whole point of strict parsing: an unclearable level must fail at
    load time, not after the player has bounced a ball for two minutes."""
    with pytest.raises(LevelParseError) as exc:
        parse_level("# name: Empty\n# speed: 1.0\n#############\n",
                    source="empty.lvl")
    assert "destructible" in str(exc.value)


def test_level_with_no_grid_at_all_is_rejected():
    with pytest.raises(LevelParseError):
        parse_level("# name: N\n# speed: 1.0\n")


def test_bricks_are_immutable_as_a_tuple_on_the_level():
    assert isinstance(parse_level(GOOD).bricks, tuple)
