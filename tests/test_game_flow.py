import pytest

from conftest import make_state

from dxball.core import constants as C
from dxball.core.entities import Capsule, Laser, PowerUpKind
from dxball.core.events import (
    BrickDestroyed, ExtraLife, GameOver, LevelComplete, LifeLost,
)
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


def test_level_bonus_actually_lands_in_the_score(rng):
    """LevelComplete.bonus and state.score are independent data -- the event
    payload could be right while _award was never called. This is the same
    class of gap the brick-scoring tests had in Task 9/12's fix rounds.

    ONE's only brick is destroyed in the same run and pays its own points
    (via _destroy -> _award) before the level-complete bonus lands, so the
    assertion accounts for both instead of assuming score == bonus."""
    state = make_state(ONE, TWO, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    brick = state.bricks[0]
    left, _, right, bottom = brick.aabb()
    state.balls[0].pos = Vec2((left + right) / 2, bottom + 10.0)
    state.balls[0].vel = Vec2(0.0, -state.ball_speed)
    score_before = state.score
    events = run(state, 60)
    complete = next(e for e in events if isinstance(e, LevelComplete))
    brick_points = sum(e.points for e in events if isinstance(e, BrickDestroyed))
    assert state.score == score_before + brick_points + complete.bonus


def test_skull_removes_the_lowest_ball_specifically(rng):
    """test_skull_removes_exactly_one_ball only counts survivors, so
    max(...) -> min(...) or -> balls[0] would still pass it. Pin which ball
    survives, not just how many."""
    state = make_state(ONE, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    grant(state, PowerUpKind.MULTI_BALL)
    assert len(state.balls) == 3
    lowest = max(state.balls, key=lambda b: b.pos.y)
    grant(state, PowerUpKind.SKULL)
    assert lowest not in state.balls
    assert len(state.balls) == 2


def test_dying_on_the_last_life_does_not_lose_a_second_life(rng):
    """_lose_life's phase guard exists specifically to stop a second
    LifeLost/GameOver pair firing when _cull_lost_balls re-enters after
    lives already hit zero. Deleting the guard leaves the whole suite green,
    so pin it directly: exactly one LifeLost, exactly one GameOver, and
    lives never goes negative."""
    state = make_state(ONE, rng=rng)
    state.lives = 1
    events = kill_ball(state)
    life_lost = [e for e in events if isinstance(e, LifeLost)]
    game_over = [e for e in events if isinstance(e, GameOver)]
    assert len(life_lost) == 1
    assert len(game_over) == 1
    assert life_lost[0].lives_remaining == 0
    assert state.lives == 0


def test_clearing_the_last_brick_completes_the_level_even_if_the_ball_is_also_lost(rng):
    """If the ball that clears the last brick also falls out of play the same
    step, level completion must win -- the player cleared the level and must
    not be charged a life or sent to GAME_OVER for it."""
    state = make_state(ONE, TWO, rng=rng)
    state.lives = 1
    state.step(C.PHYSICS_DT, FIRE)
    brick = state.bricks[0]
    state.lasers.append(Laser(pos=brick.center()))
    ball = state.balls[0]
    ball.stuck = False
    ball.pos = Vec2(400.0, C.PLAYFIELD_B + 50.0)
    ball.vel = Vec2(0.0, state.ball_speed)
    events = run(state, 1)
    assert any(isinstance(e, LevelComplete) for e in events)
    assert state.phase is Phase.LEVEL_COMPLETE
    assert state.lives == 1


def test_warp_completing_the_level_is_not_reverted_by_a_same_step_ball_loss(rng):
    """WARP can complete a level the same step the only ball falls out of
    play. The completion, and its bonus, must stick -- not be reverted by
    _lose_life running afterward in the same step.

    grant()'s capsule falls from just above the paddle and is caught within
    a step or two, well before an undisturbed ball could fall out of play --
    so a clean grant() alone does not exercise the race. Instead the capsule
    is placed for an immediate catch and the ball is displaced out of bounds
    first, matching the reproduction that exposed Finding 2: both the catch
    and the ball loss land in the same step() call.
    """
    state = make_state(ONE, TWO, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    state.capsules.append(
        Capsule(pos=Vec2(state.paddle.center_x, C.PADDLE_Y - 5.0),
                kind=PowerUpKind.WARP))
    ball = state.balls[0]
    ball.stuck = False
    ball.pos = Vec2(400.0, C.PLAYFIELD_B + 50.0)
    ball.vel = Vec2(0.0, state.ball_speed)
    events = run(state, 1)
    assert any(isinstance(e, LevelComplete) for e in events)
    assert state.phase is Phase.LEVEL_COMPLETE
    assert state.lives == C.STARTING_LIVES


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


def test_skull_emptying_the_balls_from_inside_the_capsule_loop_still_clears_capsules(rng):
    """_kill_lowest_ball used to call _lose_life itself, and _lose_life's
    self.capsules.clear() would then run from INSIDE _move_capsules' own
    iteration -- emptying the very list being walked. The subsequent
    self.capsules = surviving silently restored any capsule that had already
    been appended to `surviving` before the SKULL was reached, so a bystander
    still falling when SKULL is caught would survive a life loss that should
    have cleared it.

    The ordering matters: the bystander must be processed BEFORE the SKULL,
    or the corruption this pins does not manifest. Reverting the fix (calling
    _lose_life from _kill_lowest_ball again) leaves the rest of the suite
    green -- this is the only test that catches it."""
    state = make_state(rng=rng)
    state.lives = 2
    state.step(C.PHYSICS_DT, FIRE)
    state.capsules.append(Capsule(pos=Vec2(400.0, 200.0), kind=PowerUpKind.EXPAND))
    state.capsules.append(
        Capsule(pos=Vec2(state.paddle.center_x, C.PADDLE_Y - 5.0), kind=PowerUpKind.SKULL)
    )
    ball = state.balls[0]
    ball.stuck = False
    ball.pos = Vec2(400.0, C.PLAYFIELD_B + 50.0)
    ball.vel = Vec2(0.0, state.ball_speed)

    state.step(C.PHYSICS_DT, HOLD)

    assert state.capsules == [], (
        "a bystander capsule survived a life loss that should have cleared it"
    )


def test_two_warps_caught_in_the_same_step_only_complete_the_level_once(rng):
    """WARP called _complete_level with no phase guard, unlike the normal
    clear path -- so two WARP capsules caught in the same step (the capsule
    cap allows up to 3 in flight) ran it twice, emitting two LevelComplete
    events and paying the bonus twice for one level."""
    state = make_state(ONE, TWO, rng=rng)
    state.step(C.PHYSICS_DT, FIRE)
    y = C.PADDLE_Y - 5.0
    state.capsules.append(
        Capsule(pos=Vec2(state.paddle.center_x - 15, y), kind=PowerUpKind.WARP)
    )
    state.capsules.append(
        Capsule(pos=Vec2(state.paddle.center_x + 15, y), kind=PowerUpKind.WARP)
    )

    events = state.step(C.PHYSICS_DT, HOLD)

    completions = [e for e in events if isinstance(e, LevelComplete)]
    assert len(completions) == 1, (
        f"expected one LevelComplete, got {len(completions)}: "
        f"{[e.bonus for e in completions]}"
    )
    assert state.score == completions[0].bonus
