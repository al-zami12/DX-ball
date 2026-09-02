import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from dxball import app
from dxball.core import constants as C
from dxball.core.game import InputState, Phase


@pytest.fixture
def game():
    pygame.init()
    g = app.Game(headless=True)
    yield g
    pygame.quit()


def test_game_boots_with_the_shipped_levels(game):
    assert len(game.state.levels) == 12
    assert game.screen.get_size() == (C.WINDOW_W, C.WINDOW_H)


def test_one_update_and_one_render_do_not_raise(game):
    game.update(1.0 / 60.0)
    game.render()


def test_space_leaves_the_title_screen(game):
    assert game.mode == app.Mode.TITLE
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    assert game.mode == app.Mode.PLAYING


def test_escape_toggles_pause(game):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert game.mode == app.Mode.PAUSED
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert game.mode == app.Mode.PLAYING


def test_a_paused_game_does_not_advance(game):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    before = game.state.balls[0].pos
    for _ in range(30):
        game.update(1.0 / 60.0)
    assert game.state.balls[0].pos == before


def test_a_long_frame_does_not_spiral(game):
    """A stalled frame must be capped, not replayed as hundreds of steps."""
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    game.update(10.0)
    assert game.steps_last_update <= C.MAX_FRAME_TIME / C.PHYSICS_DT + 1


def test_physics_runs_at_the_fixed_rate_regardless_of_frame_time(game):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    total = 0
    for _ in range(60):
        game.update(1.0 / 60.0)
        total += game.steps_last_update
    assert total == pytest.approx(120, abs=2)


def test_m_toggles_mute(game):
    before = game.audio.muted
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m))
    assert game.audio.muted is not before


def test_accumulator_is_drained_on_a_phase_transition(game):
    """A physics sub-step that completes a level can leave leftover
    accumulator time when the update loop breaks early. Left undrained, the
    next frame's alpha exceeds 1.0 -- confirmed at 29.0 in a real repro.

    Setting mode/phase directly (as test_space_on_level_complete_advances
    does) bypasses Game.update()'s sub-step loop entirely -- update() only
    touches the accumulator while self.mode is Mode.PLAYING, so a
    pre-transitioned mode takes the early-return branch and never reaches
    the break this fix targets. To actually exercise that break, the
    transition has to happen live: launch the ball with no destructible
    bricks left, so the level completes on the very first physics sub-step
    of a real-dt frame, leaving most of that frame's time undrained.
    """
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    game.state.bricks = []
    game._read_input = lambda: InputState(fire=True)
    game.update(0.2417)
    assert game.mode == app.Mode.LEVEL_COMPLETE
    assert game.accumulator == 0.0


def test_space_on_level_complete_advances(game):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    game.state.phase = Phase.LEVEL_COMPLETE
    game.mode = app.Mode.LEVEL_COMPLETE
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    assert game.state.level_index == 1
    assert game.mode == app.Mode.PLAYING


def test_holding_the_transition_key_does_not_auto_launch_the_ball(game):
    """GameState.step's dt<=0 guard exists specifically to keep fire-key edge
    detection current on frames the core doesn't simulate -- but Game.update
    used to skip calling step() at all on non-PLAYING frames, so that guard
    never ran and a fire key held across a screen transition read as a fresh
    press on the very first live frame, launching the ball before the player
    had any chance to position the paddle.

    A single KEYDOWN->update() pair can't isolate this: the KEYDOWN that
    leaves TITLE and the fire read on the very next update() are the same
    physical press, so that press is legitimately fresh and launching is
    correct. The bug only shows up when fire is already being held during a
    prior TITLE-mode frame (no fresh KEYDOWN that frame, just the key held
    down), so an update() call while still on TITLE comes first here.
    """
    game._read_input = lambda: InputState(fire=True)
    game.update(1.0 / 60.0)  # still on TITLE, fire held from before
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    game.update(1.0 / 60.0)  # first PLAYING frame, fire still held
    ball = game.state.balls[0]
    assert ball.stuck, "ball launched despite fire being held from before the transition"


def test_a_real_game_runs_for_twenty_seconds_through_update_and_render(game):
    """The only test in the suite that drives a ball actually in flight
    through the full update()+render() stack rather than stubbing input or
    leaving the ball stuck. Catches a core<->shell wiring regression that no
    core-only or shell-mode-transition test could see."""
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    game._read_input = lambda: InputState(fire=True, right=True)
    for _ in range(1200):
        game.update(1.0 / 60.0)
        game.render()
    assert game.state.lives >= 0
    assert game.state.lives <= C.STARTING_LIVES
    assert game.state.phase in (Phase.SERVING, Phase.PLAYING,
                                Phase.LEVEL_COMPLETE, Phase.GAME_OVER)
    assert game.state.score >= 0


def test_space_after_game_over_restarts(game):
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    game.state.score = 5000
    game.state.phase = Phase.GAME_OVER
    game.mode = app.Mode.GAME_OVER
    game.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
    assert game.state.score == 0
    assert game.state.lives == C.STARTING_LIVES
