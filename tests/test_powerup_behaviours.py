import pytest

from conftest import make_state

from dxball.core import constants as C
from dxball.core.entities import Capsule, PowerUpKind
from dxball.core.events import BrickDestroyed, LaserFired
from dxball.core.game import InputState
from dxball.core.vector import Vec2

HOLD = InputState()
FIRE = InputState(fire=True)

COLUMN = "# name: T\n# speed: 1.0\n......R......\n......O......\n......Y......\n"


def run(state, steps, inputs=HOLD):
    events = []
    for _ in range(steps):
        events.extend(state.step(C.PHYSICS_DT, inputs))
    return events


def grant(state, kind):
    state.capsules.append(
        Capsule(pos=Vec2(state.paddle.center_x, C.PADDLE_Y - 40.0), kind=kind))
    run(state, 40)


def test_multi_ball_turns_one_ball_into_three(state):
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.MULTI_BALL)
    assert len(state.balls) == 3


def test_multi_ball_gives_the_new_balls_distinct_directions(state):
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.MULTI_BALL)
    headings = {round(b.vel.x, 4) for b in state.balls}
    assert len(headings) == 3
    # Distinct vel.x values alone would pass a bug that fans both children
    # the same way by different amounts (say +11 and +22 degrees). The
    # original ball was served with drift=0, i.e. straight up (vel.x == 0),
    # so the two spawned children must fan symmetrically about that heading.
    original_vx = next(b.vel.x for b in state.balls
                       if b.vel.x == pytest.approx(0.0, abs=1e-9))
    others = sorted(b.vel.x for b in state.balls
                    if b.vel.x != pytest.approx(0.0, abs=1e-9))
    assert len(others) == 2
    assert others[0] == pytest.approx(-others[1]), (
        "the two new balls should fan symmetrically about the original heading"
    )
    assert original_vx == pytest.approx(0.0, abs=1e-9)


def test_multi_ball_keeps_every_ball_at_the_current_speed(state):
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.MULTI_BALL)
    for ball in state.balls:
        assert ball.vel.length() == pytest.approx(state.ball_speed)


def test_multi_ball_does_not_split_a_stuck_ball(state):
    grant(state, PowerUpKind.MULTI_BALL)
    assert len(state.balls) == 1


def test_multi_ball_is_capped(state):
    """Uncapped, repeated MULTI_BALL pickups reach 3 -> 9 -> 27 -> 81 balls,
    the last of which exceeds the physics frame budget outright. The cap
    exists to bound _earliest_hit's O(balls x bricks) rescan cost."""
    state.step(C.PHYSICS_DT, FIRE)
    for _ in range(6):
        grant(state, PowerUpKind.MULTI_BALL)
    assert len(state.balls) <= C.MAX_BALLS


def test_catch_makes_the_ball_stick_to_the_paddle(state):
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.CATCH)
    ball = state.balls[0]
    ball.pos = Vec2(state.paddle.center_x + 20.0, C.PADDLE_Y - 40.0)
    ball.vel = Vec2(0.0, state.ball_speed)
    run(state, 30)
    assert state.balls[0].stuck is True


def test_a_caught_ball_keeps_its_offset_and_relaunches_on_fire(state):
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.CATCH)
    ball = state.balls[0]
    ball.pos = Vec2(state.paddle.center_x + 20.0, C.PADDLE_Y - 40.0)
    ball.vel = Vec2(0.0, state.ball_speed)
    run(state, 30)
    assert state.balls[0].stuck_offset == pytest.approx(20.0, abs=3.0)
    run(state, 1, FIRE)
    assert state.balls[0].stuck is False
    assert state.balls[0].vel.y < 0.0


def test_laser_fires_on_the_fire_key(state):
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.LASER)
    events = run(state, 1, FIRE)
    assert any(isinstance(e, LaserFired) for e in events)
    assert len(state.lasers) >= 1


def test_lasers_are_capped_in_flight(state):
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.LASER)
    for _ in range(20):
        run(state, 1, FIRE)
        run(state, 1, HOLD)
    assert len(state.lasers) <= C.LASER_MAX_IN_FLIGHT


def test_lasers_travel_upward_and_destroy_bricks(rng):
    state = make_state(COLUMN, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.LASER)
    lowest = max(state.bricks, key=lambda b: b.row)
    state.paddle.center_x = (lowest.aabb()[0] + lowest.aabb()[2]) / 2
    events = run(state, 1, FIRE)
    events += run(state, 200)
    assert any(isinstance(e, BrickDestroyed) for e in events)


def test_lasers_leave_play_at_the_ceiling(state):
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.LASER)
    run(state, 1, FIRE)
    run(state, 400)
    assert state.lasers == []


def test_no_laser_without_the_powerup(state):
    state.step(C.PHYSICS_DT, FIRE)
    events = run(state, 1, FIRE)
    assert not any(isinstance(e, LaserFired) for e in events)


def test_power_ball_smashes_through_without_deflecting(rng):
    """The 25-step window matters: the brick column sits only ~42 px below the
    ceiling, so the ball clears all three bricks by step 16 and then bounces
    off the ceiling at step 34. Asserting after that reads a legitimate wall
    bounce as a failure to pierce."""
    state = make_state(COLUMN, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.POWER_BALL)
    lowest = max(state.bricks, key=lambda b: b.row)
    left, top, right, bottom = lowest.aabb()
    ball = state.balls[0]
    ball.pos = Vec2((left + right) / 2, bottom + ball.radius + 2.0)
    ball.vel = Vec2(0.0, -state.ball_speed)
    run(state, 25)
    assert state.balls[0].vel.y < 0.0  # never turned around
    assert len(state.bricks) < 3


def test_power_ball_still_bounces_off_walls(state):
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.POWER_BALL)
    ball = state.balls[0]
    ball.pos = Vec2(C.PLAYFIELD_L + ball.radius + 1.0, 400.0)
    ball.vel = Vec2(-state.ball_speed, 0.0)
    run(state, 10)
    assert state.balls[0].vel.x > 0.0


def test_power_ball_does_not_pass_through_gold(rng):
    """Power ball pierces destructible bricks but must still bounce off gold.
    The level needs at least one destructible brick or the parser rejects it
    as unclearable, so a lone red sits at column 0, well away from the gold
    the ball is aimed at."""
    state = make_state("# name: T\n# speed: 1.0\nR.....#......\n", rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.POWER_BALL)
    gold = next(b for b in state.bricks if b.is_indestructible)
    left, _, right, bottom = gold.aabb()
    ball = state.balls[0]
    ball.pos = Vec2((left + right) / 2, bottom + ball.radius + 2.0)
    ball.vel = Vec2(0.0, -state.ball_speed)
    run(state, 30)
    assert state.balls[0].vel.y > 0.0, "power ball punched through gold"
    assert gold in state.bricks, "gold was destroyed"


def test_power_ball_through_hardened_silver_does_not_freeze(rng):
    """A pierced brick that SURVIVES leaves the ball at the contact point with
    its velocity still pointing into it, so the next sub-step re-hits at t=0.
    Each re-hit spends one of MAX_IMPACTS_PER_STEP while advancing the ball
    almost nothing. Hardened silver (level 8+) takes three hits and is the
    deepest case the game can produce -- make_state would give level 1 and
    only two hits, so the level is built directly here."""
    from dxball.core.game import GameState
    from dxball.core.level import parse_level

    level = parse_level("# name: T\n# speed: 1.0\n.....SSS.....\n",
                        source="<hardened>",
                        level_number=C.SILVER_HARD_FROM_LEVEL)
    assert level.bricks[0].hits_left == C.SILVER_HITS_HARD, (
        "fixture assumption: this level must produce hardened silver"
    )
    state = GameState([level], rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.POWER_BALL)

    target = state.bricks[len(state.bricks) // 2]
    left, _, right, bottom = target.aabb()
    ball = state.balls[0]
    ball.pos = Vec2((left + right) / 2, bottom + ball.radius + 2.0)
    ball.vel = Vec2(0.0, -state.ball_speed)

    positions = []
    for _ in range(120):
        state.step(C.PHYSICS_DT, HOLD)
        if not state.balls:
            break
        positions.append(state.balls[0].pos.y)

    assert positions, "ball left play immediately"
    travelled = abs(positions[-1] - positions[0])
    assert travelled > C.BALL_RADIUS, (
        f"ball advanced only {travelled:.2f}px over 120 steps -- it is stuck "
        f"re-hitting a surviving pierced brick"
    )
