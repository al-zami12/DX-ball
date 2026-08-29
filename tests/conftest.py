"""Shared fixtures. Builds GameStates from inline level text so tests never
depend on the shipped level files."""

import random

import pytest

from dxball.core.game import GameState
from dxball.core.level import Level, parse_level

ONE_BRICK = """\
# name: One Brick
# speed: 1.0
......R......
"""

NO_BRICKS_IN_THE_WAY = """\
# name: Corner Brick
# speed: 1.0
R............
"""


@pytest.fixture
def rng() -> random.Random:
    """Seeded so capsule drops are reproducible."""
    return random.Random(20260829)


def make_state(*texts: str, rng: random.Random | None = None) -> GameState:
    levels: list[Level] = [
        parse_level(t, source=f"<test {i}>", level_number=i)
        for i, t in enumerate(texts or (ONE_BRICK,), start=1)
    ]
    return GameState(levels, rng=rng or random.Random(20260829))


@pytest.fixture
def state(rng) -> GameState:
    return make_state(NO_BRICKS_IN_THE_WAY, rng=rng)
