import pytest

from conftest import make_state

from dxball.core import constants as C
from dxball.core.entities import Capsule, PowerUpKind
from dxball.core.events import ExtraLife, GameOver, LevelComplete, LifeLost
from dxball.core.game import InputState, Phase
from dxball.core.vector import Vec2

HOLD = InputState()
FIRE = InputState(fire=True)

ONE = "# name: One\n# speed: 1.0\n......R......\n"
TWO = "# name: Two\n# speed: 1.2\n......O......\n"


def run(state, steps, inputs=HOLD):
    events = []
    for _ in range(steps):
        events.extend(state.step(C.PHYSICS_DT, inputs))
    return events


def kill_ball(state):
    state.step(C.PHYSICS_DT, FIRE)
    for ball in state.balls:
        ball.stuck = False
        ball.pos = Vec2(400.0, C.PLAYFIELD_B + 50.0)
        ball.vel = Vec2(0.0, state.ball_speed)
    return run(state, 3)


def grant(state, kind):
    state.capsules.append(
        Capsule(pos=Vec2(state.paddle.center_x, C.PADDLE_Y - 40.0), kind=kind))
    run(state, 40)


def test_losing_the_last_ball_costs_a_life_and_reserves(rng):
    state = make_state(ONE, rng=rng)
    events = kill_ball(state)
    assert any(isinstance(e, LifeLost) for e in events)
    assert state.lives == C.STARTING_LIVES - 1
    assert state.phase is Phase.SERVING
    assert len(state.balls) == 1
    assert state.balls[0].stuck is True


def test_losing_one_of_several_balls_costs_nothing(rng):
    state = make_state(ONE, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.MULTI_BALL)
    assert len(state.balls) == 3
    doomed = state.balls[0]
    doomed.pos = Vec2(400.0, C.PLAYFIELD_B + 50.0)
    doomed.vel = Vec2(0.0, state.ball_speed)
    events = run(state, 3)
    assert not any(isinstance(e, LifeLost) for e in events)
    assert state.lives == C.STARTING_LIVES
    assert len(state.balls) == 2


def test_losing_a_life_clears_timed_powerups(rng):
    state = make_state(ONE, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.EXPAND)
    assert state.paddle.width == pytest.approx(C.PADDLE_W_WIDE)
    kill_ball(state)
    assert state.timers == {}
    assert state.paddle.width == pytest.approx(C.PADDLE_W_NORMAL)


def test_losing_a_life_clears_capsules_and_lasers(rng):
    state = make_state(ONE, rng=rng)
    state.capsules.append(Capsule(pos=Vec2(400.0, 200.0),
                                  kind=PowerUpKind.EXPAND))
    kill_ball(state)
    assert state.capsules == []
    assert state.lasers == []


def test_running_out_of_lives_ends_the_game(rng):
    state = make_state(ONE, rng=rng)
    events = []
    for _ in range(C.STARTING_LIVES):
        events += kill_ball(state)
    assert state.lives == 0
    assert state.phase is Phase.GAME_OVER
    assert any(isinstance(e, GameOver) for e in events)


def test_a_finished_game_ignores_further_steps(rng):
    state = make_state(ONE, rng=rng)
    for _ in range(C.STARTING_LIVES):
        kill_ball(state)
    score_before = state.score
    assert run(state, 100, FIRE) == []
    assert state.score == score_before


def test_clearing_every_brick_completes_the_level(rng):
    state = make_state(ONE, TWO, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    brick = state.bricks[0]
    left, _, right, bottom = brick.aabb()
    state.balls[0].pos = Vec2((left + right) / 2, bottom + 10.0)
    state.balls[0].vel = Vec2(0.0, -state.ball_speed)
    events = run(state, 60)
    assert any(isinstance(e, LevelComplete) for e in events)
    assert state.phase is Phase.LEVEL_COMPLETE


def test_level_bonus_counts_remaining_lives(rng):
    state = make_state(ONE, TWO, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    brick = state.bricks[0]
    left, _, right, bottom = brick.aabb()
    state.balls[0].pos = Vec2((left + right) / 2, bottom + 10.0)
    state.balls[0].vel = Vec2(0.0, -state.ball_speed)
    events = run(state, 60)
    complete = next(e for e in events if isinstance(e, LevelComplete))
    assert complete.bonus == (C.LEVEL_CLEAR_BONUS
                              + C.LIFE_REMAINING_BONUS * state.lives)


def test_gold_only_levels_never_block_completion(rng):
    """Indestructible bricks must not count toward 'bricks remaining'."""
    state = make_state("# name: G\n# speed: 1.0\n#####R#######\n", rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    brick = next(b for b in state.bricks if not b.is_indestructible)
    left, _, right, bottom = brick.aabb()
    state.balls[0].pos = Vec2((left + right) / 2, bottom + 10.0)
    state.balls[0].vel = Vec2(0.0, -state.ball_speed)
    events = run(state, 60)
    assert any(isinstance(e, LevelComplete) for e in events)


def test_advance_level_moves_to_the_next_level_and_reserves(rng):
    state = make_state(ONE, TWO, rng=rng)
    state.advance_level()
    assert state.level_index == 1
    assert state.level.name == "Two"
    assert state.phase is Phase.SERVING
    assert state.cycle == 0


def test_finishing_the_last_level_recycles_faster(rng):
    state = make_state(ONE, TWO, rng=rng)
    state.advance_level()
    speed_before = state.speed_multiplier
    state.advance_level()
    assert state.level_index == 0
    assert state.cycle == 1
    assert state.speed_multiplier > state.levels[0].speed
    assert state.speed_multiplier == pytest.approx(
        state.levels[0].speed * (1.0 + C.ENDLESS_SPEED_STEP))
    assert speed_before > 0.0


def test_warp_completes_the_level_immediately(rng):
    state = make_state(ONE, TWO, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.WARP)
    assert state.phase is Phase.LEVEL_COMPLETE
    assert state.bricks  # the bricks were skipped, not destroyed


def test_extra_life_capsule_grants_a_life(rng):
    state = make_state(ONE, rng=rng)
    grant(state, PowerUpKind.EXTRA_LIFE)
    assert state.lives == C.STARTING_LIVES + 1


def test_skull_removes_exactly_one_ball(rng):
    state = make_state(ONE, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.MULTI_BALL)
    assert len(state.balls) == 3
    grant(state, PowerUpKind.SKULL)
    assert len(state.balls) == 2


def test_skull_on_the_last_ball_costs_a_life(rng):
    state = make_state(ONE, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.SKULL)
    assert state.lives == C.STARTING_LIVES - 1
    assert state.phase is Phase.SERVING


def test_crossing_the_score_threshold_grants_an_extra_life(rng):
    state = make_state(ONE, rng=rng)
    events = []
    state._award(C.EXTRA_LIFE_INTERVAL - 1, events)
    assert state.lives == C.STARTING_LIVES
    state._award(1, events)
    assert state.lives == C.STARTING_LIVES + 1
    assert any(isinstance(e, ExtraLife) for e in events)


def test_extra_life_is_granted_once_per_threshold_not_once_per_award(rng):
    state = make_state(ONE, rng=rng)
    events = []
    state._award(C.EXTRA_LIFE_INTERVAL * 3, events)
    assert state.lives == C.STARTING_LIVES + 3
    state._award(1, events)
    assert state.lives == C.STARTING_LIVES + 3


def test_every_instant_powerup_actually_does_something(rng):
    """Since Task 10 several instant kinds were spawnable but inert -- a player
    could catch a capsule and have nothing happen. Task 12 closes the last of
    them, so pin the whole set: every INSTANT_POWERUP must change observable
    state when collected."""
    from dxball.core.entities import INSTANT_POWERUPS

    inert = []
    for kind in sorted(INSTANT_POWERUPS, key=lambda k: k.name):
        state = make_state(ONE, TWO, rng=rng)
        state.step(C.PHYSICS_DT, FIRE)
        before = (state.score, state.lives, len(state.balls), state.phase)
        state._collect(kind, [])
        after = (state.score, state.lives, len(state.balls), state.phase)
        if before == after:
            inert.append(kind.name)

    assert not inert, f"these instant power-ups do nothing when collected: {inert}"
