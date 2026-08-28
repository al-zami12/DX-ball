"""Reading .lvl files. Strict by design — see spec section 4."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from dxball.core import constants as C
from dxball.core.entities import (
    CHAR_TO_KIND,
    Brick,
    BrickKind,
    silver_hits_for_level,
)

EMPTY_CELL = "."
_REQUIRED_HEADERS = ("name", "speed")


class LevelParseError(Exception):
    """A .lvl file is malformed or unplayable."""


@dataclass(frozen=True, slots=True)
class Level:
    name: str
    speed: float
    bricks: tuple[Brick, ...]

    def destructible_count(self) -> int:
        return sum(1 for b in self.bricks if not b.is_indestructible)


def parse_level(text: str, source: str = "<string>", level_number: int = 1) -> Level:
    headers: dict[str, str] = {}
    grid_lines: list[tuple[int, str]] = []  # (1-based line number, content)
    grid_started = False

    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.rstrip()
        if line.startswith("# ") and not grid_started:
            body = line[2:].strip()
            if ":" in body:
                key, _, value = body.partition(":")
                key = key.strip().lower()
                if key in _REQUIRED_HEADERS:
                    headers[key] = value.strip()
            continue  # any other '#' line is a comment
        if not line:
            if grid_started:
                break  # a blank line ends the grid
            continue
        grid_started = True
        grid_lines.append((lineno, line))

    for key in _REQUIRED_HEADERS:
        if key not in headers:
            raise LevelParseError(f"{source}: missing required header '{key}'")

    try:
        speed = float(headers["speed"])
    except ValueError:
        raise LevelParseError(
            f"{source}: header 'speed' must be a number, got {headers['speed']!r}"
        ) from None

    if not grid_lines:
        raise LevelParseError(f"{source}: file contains no brick grid")
    if len(grid_lines) > C.GRID_ROWS_MAX:
        raise LevelParseError(
            f"{source}: grid has {len(grid_lines)} rows, "
            f"maximum is {C.GRID_ROWS_MAX}"
        )

    bricks: list[Brick] = []
    for row, (lineno, line) in enumerate(grid_lines):
        if len(line) != C.GRID_COLS:
            raise LevelParseError(
                f"{source}: line {lineno}: row is {len(line)} columns wide, "
                f"expected exactly {C.GRID_COLS}"
            )
        for col, char in enumerate(line):
            if char == EMPTY_CELL:
                continue
            kind = CHAR_TO_KIND.get(char)
            if kind is None:
                raise LevelParseError(
                    f"{source}: line {lineno}: unknown brick character {char!r} "
                    f"at column {col + 1}"
                )
            bricks.append(
                Brick(col=col, row=row, kind=kind,
                      hits_left=_starting_hits(kind, level_number))
            )

    level = Level(name=headers["name"], speed=speed, bricks=tuple(bricks))
    if level.destructible_count() == 0:
        raise LevelParseError(
            f"{source}: level has no destructible bricks and can never be cleared"
        )
    return level


def _starting_hits(kind: BrickKind, level_number: int) -> int:
    if kind is BrickKind.SILVER:
        return silver_hits_for_level(level_number)
    if kind is BrickKind.GOLD:
        return 1  # never consumed; gold is filtered by is_indestructible
    return 1


def load_level(path: Path, level_number: int = 1) -> Level:
    return parse_level(
        path.read_text(encoding="utf-8"),
        source=path.name,
        level_number=level_number,
    )


def load_all_levels(directory: Path) -> list[Level]:
    paths = sorted(directory.glob("*.lvl"))
    if not paths:
        raise LevelParseError(f"{directory}: no .lvl files found")
    return [load_level(p, level_number=i) for i, p in enumerate(paths, start=1)]
