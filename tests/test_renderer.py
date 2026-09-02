import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from conftest import make_state

from dxball.core import constants as C
from dxball.core.entities import BrickKind, Capsule, PowerUpKind
from dxball.core.events import BrickDestroyed
from dxball.core.game import InputState, Phase
from dxball.core.vector import Vec2
from dxball.shell.hud import draw_hud
from dxball.shell.renderer import BRICK_COLORS, Renderer
from dxball.shell.screens import (
    draw_game_over, draw_level_complete, draw_pause, draw_title,
)

BUSY = """\
# name: Render Test
# speed: 1.0
.RRRXRRRXRRR.
.OSOSOSOSOSO.
.#Y#Y#Y#Y#Y#.
"""


@pytest.fixture(scope="module", autouse=True)
def _pygame():
    pygame.init()
    yield
    pygame.quit()


@pytest.fixture
def surface():
    return pygame.Surface((C.WINDOW_W, C.WINDOW_H))


def test_every_brick_kind_has_a_colour():
    assert set(BRICK_COLORS) == set(BrickKind)


def test_brick_colours_are_valid_rgb():
    for colour in BRICK_COLORS.values():
        assert len(colour) == 3
        assert all(0 <= c <= 255 for c in colour)


def test_drawing_a_full_playfield_leaves_visible_pixels(surface, rng):
    state = make_state(BUSY, rng=rng)
    Renderer(surface).draw(state, alpha=0.0)
    colours = {surface.get_at((x, y))[:3]
               for x in range(0, C.WINDOW_W, 7)
               for y in range(0, C.WINDOW_H, 7)}
    assert len(colours) > 3, "playfield rendered as a flat field"


def test_drawing_is_idempotent_and_does_not_mutate_state(surface, rng):
    state = make_state(BUSY, rng=rng)
    before = (state.score, state.lives, len(state.bricks),
              state.balls[0].pos, state.phase)
    renderer = Renderer(surface)
    renderer.draw(state, alpha=0.0)
    renderer.draw(state, alpha=0.5)
    after = (state.score, state.lives, len(state.bricks),
             state.balls[0].pos, state.phase)
    assert before == after


def test_drawing_with_every_entity_present_does_not_raise(surface, rng):
    state = make_state(BUSY, rng=rng)
    state.step(C.PHYSICS_DT, InputState(fire=True))
    state.capsules.append(Capsule(pos=Vec2(300.0, 400.0),
                                  kind=PowerUpKind.EXPAND))
    state.timers[PowerUpKind.LASER] = 5.0
    state.step(C.PHYSICS_DT, InputState(fire=True))
    renderer = Renderer(surface)
    renderer.add_particles([BrickDestroyed(pos=Vec2(200.0, 300.0),
                                           kind=BrickKind.RED, points=100)])
    renderer.draw(state, alpha=0.25)


def test_particles_expire(surface, rng):
    state = make_state(BUSY, rng=rng)
    renderer = Renderer(surface)
    renderer.add_particles([BrickDestroyed(pos=Vec2(200.0, 300.0),
                                           kind=BrickKind.RED, points=100)])
    assert renderer.particles
    for _ in range(600):
        renderer.update_particles(C.PHYSICS_DT)
    assert renderer.particles == []


def test_hud_draws_without_raising(surface, rng):
    state = make_state(BUSY, rng=rng)
    state.score = 123_456
    state.timers[PowerUpKind.EXPAND] = 4.0
    draw_hud(surface, state, pygame.font.Font(None, 24))


def test_every_screen_draws_without_raising(surface, rng):
    state = make_state(BUSY, rng=rng)
    font = pygame.font.Font(None, 24)
    big = pygame.font.Font(None, 56)
    draw_title(surface, state, font, big)
    draw_level_complete(surface, state, font, big)
    draw_game_over(surface, state, font, big)
    draw_pause(surface, state, font, big)


def test_renderer_survives_an_empty_playfield(surface, rng):
    state = make_state(BUSY, rng=rng)
    state.bricks.clear()
    state.balls.clear()
    Renderer(surface).draw(state, alpha=0.0)
