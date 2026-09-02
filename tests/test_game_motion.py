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


def test_a_ball_below_the_paddle_is_pushed_down_not_scooped_up(state):
    """The discriminating case for minimum-translation resolution: a ball that
    has clipped past the paddle and sits below it must be pushed further down
    and allowed to leave. A fixed-direction lift teleports it up through solid
    paddle and hands the player an unearned save.

    Velocity is zero so the ball stays exactly where it is placed -- the
    ball-advance stage runs before the overlap resolver and would otherwise
    move it 3.5 px and change the geometry under test."""
    state.step(C.PHYSICS_DT, FIRE)
    state.paddle.center_x = 300.0
    ball = state.balls[0]
    ball.stuck = False
    ball.pos = Vec2(300.0, 870.0)
    ball.vel = Vec2(0.0, 0.0)

    _, _, _, paddle_bottom = state.paddle.aabb()
    events = state.step(C.PHYSICS_DT, HOLD)

    assert state.balls, "ball should still be in play this step"
    assert state.balls[0].pos.y >= paddle_bottom, (
        "ball below the paddle was scooped up through it"
    )
    assert not any(isinstance(e, PaddleBounce) for e in events), (
        "a ball under the paddle must not register as a paddle bounce"
    )


def test_a_ball_clipping_the_paddle_side_is_pushed_sideways_not_upward(state):
    """The other discriminating case: a side overlap must resolve along x and
    leave y alone. A fixed-direction lift would move it to the paddle top and
    turn a miss into a save. Zero velocity for the same reason as above."""
    state.step(C.PHYSICS_DT, FIRE)
    state.paddle.center_x = 300.0
    ball = state.balls[0]
    ball.stuck = False
    ball.pos = Vec2(352.0, 860.0)
    ball.vel = Vec2(0.0, 0.0)

    state.step(C.PHYSICS_DT, HOLD)

    assert state.balls[0].pos.x > 352.0, "ball was not pushed clear sideways"
    assert state.balls[0].pos.y == pytest.approx(860.0), (
        "side overlap was resolved vertically instead of horizontally"
    )


def test_a_ball_squeezed_between_the_wall_and_the_paddle_is_not_buried(state):
    """With the paddle flush to a wall there is no room for a sideways push,
    so the resolver must choose a vertical axis instead. Forcing the side
    push (or clamping it to the playfield) buries the ball inside the paddle,
    where the sweep's already-overlapping rule means it is never batted again
    and it tunnels straight through.

    The x placement matters: at PLAYFIELD_L + BALL_RADIUS the top, bottom and
    left penetrations all tie at 14.0 and the tie-break lifts the ball clear
    for the wrong reason, so the test would pass even against the buggy
    clamp-based version. Two pixels in, the left axis is the strict minimum
    and the infeasible-axis logic is genuinely exercised."""
    state.step(C.PHYSICS_DT, FIRE)
    state.paddle.center_x = C.PLAYFIELD_L + state.paddle.width / 2
    ball = state.balls[0]
    ball.stuck = False
    ball.pos = Vec2(C.PLAYFIELD_L + 2.0, 860.0)
    ball.vel = Vec2(0.0, 0.0)

    state.step(C.PHYSICS_DT, HOLD)

    left, top, right, bottom = state.paddle.aabb()
    ball = state.balls[0]
    inside = (left < ball.pos.x < right) and (top < ball.pos.y < bottom)
    assert not inside, f"ball buried inside the paddle at {ball.pos}"
