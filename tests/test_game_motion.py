import pytest

from conftest import make_state

from dxball.core import constants as C
from dxball.core.events import BallLost, PaddleBounce, WallBounce
from dxball.core.game import InputState, Phase
from dxball.core.vector import Vec2

HOLD = InputState()
LEFT = InputState(left=True)
RIGHT = InputState(right=True)
FIRE = InputState(fire=True)


def run(state, steps, inputs=HOLD):
    events = []
    for _ in range(steps):
        events.extend(state.step(C.PHYSICS_DT, inputs))
    return events


def test_game_starts_serving_with_a_stuck_ball(state):
    assert state.phase is Phase.SERVING
    assert len(state.balls) == 1
    assert state.balls[0].stuck is True
    assert state.lives == C.STARTING_LIVES
    assert state.score == 0


def test_stuck_ball_rides_the_paddle(state):
    start_x = state.balls[0].pos.x
    run(state, 30, RIGHT)
    assert state.paddle.center_x > (C.PLAYFIELD_L + C.PLAYFIELD_R) / 2
    assert state.balls[0].pos.x == pytest.approx(state.paddle.center_x)
    assert state.balls[0].pos.x > start_x


def test_paddle_moves_at_the_configured_speed(state):
    steps = 60
    before = state.paddle.center_x
    run(state, steps, RIGHT)
    expected = C.PADDLE_SPEED * steps * C.PHYSICS_DT
    assert state.paddle.center_x - before == pytest.approx(expected, rel=1e-6)


def test_paddle_cannot_leave_the_playfield(state):
    run(state, 2000, LEFT)
    left, _, _, _ = state.paddle.aabb()
    assert left >= C.PLAYFIELD_L - 1e-6
    run(state, 4000, RIGHT)
    _, _, right, _ = state.paddle.aabb()
    assert right <= C.PLAYFIELD_R + 1e-6


def test_fire_launches_the_ball_and_enters_playing(state):
    state.step(C.PHYSICS_DT, FIRE)
    assert state.phase is Phase.PLAYING
    assert state.balls[0].stuck is False
    assert state.balls[0].vel.y < 0.0
    assert state.balls[0].vel.length() == pytest.approx(state.ball_speed)


def test_holding_fire_does_not_relaunch_every_step(state):
    """Edge-triggered, not level-triggered: a held key must fire once."""
    state.step(C.PHYSICS_DT, FIRE)
    vel_after_launch = state.balls[0].vel
    run(state, 5, FIRE)
    assert state.balls[0].vel.y == pytest.approx(vel_after_launch.y)


def test_ball_bounces_off_the_side_wall(state):
    state.step(C.PHYSICS_DT, FIRE)
    ball = state.balls[0]
    ball.pos = Vec2(C.PLAYFIELD_L + C.BALL_RADIUS + 1.0, 400.0)
    ball.vel = Vec2(-state.ball_speed, 0.0)
    events = run(state, 5)
    assert any(isinstance(e, WallBounce) for e in events)
    assert state.balls[0].vel.x > 0.0


def test_ball_bounces_off_the_ceiling(state):
    state.step(C.PHYSICS_DT, FIRE)
    ball = state.balls[0]
    ball.pos = Vec2(400.0, C.PLAYFIELD_T + C.BALL_RADIUS + 1.0)
    ball.vel = Vec2(0.0, -state.ball_speed)
    events = run(state, 5)
    assert any(isinstance(e, WallBounce) for e in events)
    assert state.balls[0].vel.y > 0.0


def test_wall_bounce_preserves_speed(state):
    state.step(C.PHYSICS_DT, FIRE)
    speed = state.balls[0].vel.length()
    state.balls[0].pos = Vec2(C.PLAYFIELD_L + C.BALL_RADIUS + 1.0, 400.0)
    state.balls[0].vel = Vec2(-speed, -speed).with_speed(speed)
    run(state, 10)
    assert state.balls[0].vel.length() == pytest.approx(speed, rel=1e-9)


def test_ball_bounces_off_the_paddle_with_a_position_dependent_angle(state):
    state.step(C.PHYSICS_DT, FIRE)
    ball = state.balls[0]
    # Aim at the right half of the paddle, falling straight down.
    ball.pos = Vec2(state.paddle.center_x + 30.0, C.PADDLE_Y - 40.0)
    ball.vel = Vec2(0.0, state.ball_speed)
    events = run(state, 20)
    assert any(isinstance(e, PaddleBounce) for e in events)
    assert state.balls[0].vel.y < 0.0
    assert state.balls[0].vel.x > 0.0  # kicked to the right


def test_ball_below_the_paddle_is_lost(state):
    state.step(C.PHYSICS_DT, FIRE)
    state.balls[0].pos = Vec2(400.0, C.PLAYFIELD_B - 1.0)
    state.balls[0].vel = Vec2(0.0, state.ball_speed)
    events = run(state, 5)
    assert any(isinstance(e, BallLost) for e in events)


def test_a_step_of_zero_time_changes_nothing(state):
    before = (state.paddle.center_x, state.balls[0].pos)
    state.step(0.0, RIGHT)
    assert (state.paddle.center_x, state.balls[0].pos) == before


def test_paddle_sliding_into_a_ball_never_passes_through_it(state):
    """The sweep only sees the ball's velocity, but the paddle moves 5.17 px
    per step and can engulf a ball beside it; sweep_circle_aabb then reports
    no hit (already overlapping) and the paddle would slide straight through.
    The invariant is interaction, not rescue -- a side clip is shoved sideways
    and may still be lost, which is the correct outcome."""
    state.step(C.PHYSICS_DT, FIRE)
    state.paddle.center_x = 300.0
    ball = state.balls[0]
    ball.stuck = False
    ball.pos = Vec2(362.0, 858.0)
    ball.vel = Vec2(0.0, state.ball_speed)

    events = []
    for _ in range(25):
        events.extend(state.step(C.PHYSICS_DT, RIGHT))
        for b in state.balls:
            left, top, right, bottom = state.paddle.aabb()
            inside = (left < b.pos.x < right) and (top < b.pos.y < bottom)
            assert not inside, "ball centre ended up inside the paddle"

    assert any(isinstance(e, PaddleBounce) for e in events), (
        "paddle passed through the ball without interacting with it"
    )


def test_a_ball_engulfed_from_above_is_lifted_and_bounced(state):
    """When the top face is the least-penetrated, the ball is scooped onto the
    paddle and served back up with the paddle-relative angle."""
    state.step(C.PHYSICS_DT, FIRE)
    state.paddle.center_x = 300.0
    ball = state.balls[0]
    ball.stuck = False
    ball.pos = Vec2(300.0, 850.0)
    ball.vel = Vec2(0.0, state.ball_speed)

    events = state.step(C.PHYSICS_DT, HOLD)

    assert any(isinstance(e, PaddleBounce) for e in events)
    assert state.balls[0].vel.y < 0.0
    assert state.balls[0].pos.y == pytest.approx(
        state.paddle.aabb()[1] - C.BALL_RADIUS
    )
